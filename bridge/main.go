// Iris owns the only client. Each line is a request from the local Python backend.
// No network listener and no generic operation passthrough.
package main

import (
	"bufio"
	"context"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"os"
	"slices"
	"strconv"
	"strings"
	"time"

	"github.com/knallli/alpha2go/propdb"
	"github.com/knallli/alpha2go/ptpip"
)

type Request struct {
	Op, GUID, Host string
	Code           uint16
	Value          int64
	Handle         uint32
	Offset         uint64
	Count          uint32
}
type Session struct {
	port     string
	c        *ptpip.Client
	info     *ptpip.DeviceInfo
	ext      *ptpip.SonyExtInfo
	transfer bool
}
type Field struct {
	Code                      uint16
	Name, Group, Raw, Display string
	Values                    map[string]string
}

var known = map[uint16]string{
	0xD007: "Focus mode", 0xD0DF: "Shutter type", 0xD20D: "Shutter speed", 0xD20F: "Colour temperature", 0xD211: "Aspect ratio", 0xD213: "Focus status", 0xD214: "Zoom", 0xD218: "Battery", 0xD21B: "Picture effect", 0xD21D: "Movie state", 0xD21E: "ISO", 0xD221: "Live view state", 0xD224: "Exposure compensation", 0xD226: "ISO", 0xD229: "Shutter speed", 0xD22C: "Focus area", 0xD231: "Live view effect", 0xD23F: "Picture profile", 0xD241: "Movie format", 0xD242: "Movie setting", 0xD252: "JPEG quality", 0xD25F: "Zoom setting", 0xD26A: "Live view quality",
}

func label(code uint16, v int64) string {
	if code == 0xd20d || code == 0xd229 {
		if v > 0 && v>>16 > 0 && v&65535 > 0 {
			return fmt.Sprintf("%d/%d s", v>>16, v&65535)
		}
	}
	if code == 0xd21e || code == 0xd226 {
		if v&0xffffff == 0xffffff {
			return "Auto"
		}
		return fmt.Sprint(v & 0xffffff)
	}
	if code == 0xd23f && v >= 1 && v <= 10 {
		return fmt.Sprintf("PP%d", v)
	}
	info, ok := propdb.Lookup(code)
	if ok {
		if text, found := info.Labels[v]; found {
			return text
		}
		if info.Scale > 0 {
			return fmt.Sprintf("%g %s", float64(v)/info.Scale, info.Unit)
		}
	}
	return fmt.Sprint(v)
}
func describe(p ptpip.SonyProp) Field {
	code := p.Code
	f := Field{Code: code, Name: fmt.Sprintf("0x%04X", code), Group: "Other", Values: map[string]string{}, Raw: fmt.Sprint(p.Current.Int), Display: label(code, p.Current.Int)}
	info, ok := propdb.Lookup(code)
	allowed := false
	if ok {
		f.Name = info.Name
		f.Group = info.Group
		allowed = info.Danger == propdb.None && info.Widget != "readonly" && slices.Contains([]string{"Exposure", "Focus", "Drive", "White balance", "Image", "Movie", "Display"}, info.Group)
	}
	if n, yes := known[code]; yes {
		f.Name = n
		if !ok {
			f.Group = "Sony"
		}
		allowed = !slices.Contains([]uint16{0xD213, 0xD218, 0xD21D, 0xD221}, code)
	}
	if p.Type < 1 || p.Type > 8 {
		f.Raw = ""
		f.Display = "Non-numeric"
		return f
	}
	if !allowed || !p.Writable || p.Enabled != 1 {
		return f
	}
	if p.Form == 2 {
		for _, v := range p.Settable {
			f.Values[fmt.Sprint(v.Int)] = label(code, v.Int)
		}
	} else if p.Form == 1 && p.Step.Int > 0 && p.Max.Int >= p.Min.Int && p.Type <= 6 && (p.Max.Int-p.Min.Int)/p.Step.Int <= 2000 {
		for v := p.Min.Int; v <= p.Max.Int; v += p.Step.Int {
			f.Values[fmt.Sprint(v)] = label(code, v)
		}
	}
	return f
}
func (s *Session) open(ctx context.Context, r Request) error {
	guid, err := hex.DecodeString(r.GUID)
	if err != nil || len(guid) != 16 || net.ParseIP(r.Host) == nil {
		return errors.New("invalid host or pairing ID")
	}
	opts := ptpip.Options{Name: "Iris", DialTimeout: 5 * time.Second, IOTimeout: 10 * time.Second}
	copy(opts.GUID[:], guid)
	port := s.port
	if port == "" {
		port = "15740"
	}
	s.c, err = ptpip.Dial(ctx, net.JoinHostPort(r.Host, port), opts)
	if err != nil {
		return err
	}
	s.info, err = s.c.GetDeviceInfo(ctx)
	if err != nil {
		return err
	}
	if strings.TrimSpace(strings.ToUpper(s.info.Model)) != "ZV-E10" {
		return fmt.Errorf("unexpected model %q", s.info.Model)
	}
	s.transfer = r.Op == "card"
	if s.transfer {
		_, err = s.c.Transaction(ctx, 0x9210, []uint32{1, 1}, nil, nil)
	} else {
		err = s.c.OpenSession(ctx, 1)
	}
	if err != nil {
		return err
	}
	s.ext, err = s.c.SonyHandshake(ctx)
	if err != nil {
		return err
	}
	if s.transfer {
		return s.c.SonySetContentsTransferMode(ctx)
	}
	return nil
}
func (s *Session) run(ctx context.Context, r Request) (any, error) {
	if r.Op == "connect" || r.Op == "card" {
		if s.c != nil {
			return nil, errors.New("already open")
		}
		if err := s.open(ctx, r); err != nil {
			return nil, err
		}
		return map[string]any{"model": s.info.Model, "version": s.info.DeviceVersion, "controls": s.ext.Controls}, nil
	}
	if s.c == nil || s.ext == nil {
		return nil, errors.New("no session")
	}
	if s.transfer {
		return s.card(ctx, r)
	}
	c := s.c
	switch r.Op {
	case "status", "set":
		props, err := c.SonyGetProps(ctx, false)
		if err != nil {
			return nil, err
		}
		fields := []Field{}
		live := ""
		for _, p := range props {
			if p.Code == 0xd278 {
				live = p.Current.Str
				continue
			}
			f := describe(p)
			if r.Op == "set" && p.Code == r.Code {
				if _, ok := f.Values[strconv.FormatInt(r.Value, 10)]; !ok {
					return nil, errors.New("setting unavailable in this mode")
				}
				return nil, c.SonySetProp(ctx, p.Code, p.Type, ptpip.SonyValue{Int: r.Value})
			}
			fields = append(fields, f)
		}
		if r.Op == "set" {
			return nil, errors.New("setting not reported")
		}
		return map[string]any{"fields": fields, "live": live}, nil
	case "photo":
		if slices.Contains(s.ext.Controls, 0xd2c2) {
			return nil, c.SonyCapture(ctx, slices.Contains(s.ext.Controls, 0xd2c1))
		}
	case "movie":
		if slices.Contains(s.ext.Controls, 0xd2c8) {
			return nil, c.SonyToggleMovie(ctx)
		}
	case "af":
		if slices.Contains(s.ext.Controls, 0xd2c1) {
			if err := c.SonyButton(ctx, 0xd2c1, true); err != nil {
				return nil, err
			}
			time.Sleep(500 * time.Millisecond)
			return nil, c.SonyButton(ctx, 0xd2c1, false)
		}
	}
	return nil, errors.New("unsupported action")
}

func main() {
	s := Session{}
	scanner := bufio.NewScanner(os.Stdin)
	writer := json.NewEncoder(os.Stdout)
	for scanner.Scan() {
		var r Request
		if json.Unmarshal(scanner.Bytes(), &r) != nil {
			break
		}
		ctx, cancel := context.WithTimeout(context.Background(), 18*time.Second)
		result, err := s.run(ctx, r)
		cancel()
		if err != nil {
			writer.Encode(map[string]string{"error": err.Error()})
		} else {
			writer.Encode(map[string]any{"result": result})
		}
	}
	if s.c != nil {
		ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
		if s.transfer && s.ext != nil {
			s.c.SonyDisableContentsTransferMode(ctx)
		}
		s.c.CloseSession(ctx)
		s.c.Close()
		cancel()
	}
}
