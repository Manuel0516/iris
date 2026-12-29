package main

import (
	"bytes"
	"context"
	"net"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/knallli/alpha2go/ptpip"
	"github.com/knallli/alpha2go/ptpip/ptpiptest"
)

func TestRemote(t *testing.T) {
	dir := t.TempDir()
	original := bytes.Repeat([]byte{0x71, 0xe, 0, 9}, 255000)
	if err := os.WriteFile(filepath.Join(dir, "C0001.MP4"), original, 0600); err != nil {
		t.Fatal(err)
	}
	prop := ptpip.SonyProp{Code: 0x5007, Type: 4, Writable: true, Enabled: 1, Form: 2, Current: ptpip.SonyValue{Int: 280}, Settable: []ptpip.SonyValue{{Int: 280}, {Int: 400}}}
	server, err := ptpiptest.Start(ptpiptest.Options{Dir: dir, A6700: true, Model: "ZV-E10", Props: []ptpip.SonyProp{prop}})
	if err != nil {
		t.Fatal(err)
	}
	defer server.Close()
	host, port, _ := net.SplitHostPort(server.Addr())
	s := Session{port: port}
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	defer cancel()
	run := func(r Request) any {
		t.Helper()
		x, e := s.run(ctx, r)
		if e != nil {
			t.Fatal(e)
		}
		return x
	}
	run(Request{Op: "connect", Host: host, GUID: "0123456789abcdef0123456789abcdef"})
	defer s.c.Close()
	if server.Xfer9212.Load() != 0 {
		t.Fatal("transfer requested while shooting")
	}
	if _, err = s.run(ctx, Request{Op: "set", Code: 0x5007, Value: 350}); err == nil {
		t.Fatal("accepted unsupported value")
	}
	run(Request{Op: "set", Code: 0x5007, Value: 400})
	fields := run(Request{Op: "status"}).(map[string]any)["fields"].([]Field)
	if len(fields) != 1 || fields[0].Raw != "400" {
		t.Fatal(fields)
	}
	run(Request{Op: "af"})
	if len(server.Controls()) != 2 {
		t.Fatal("missing focus release")
	}
	// The simulator only supports standard session open. Test card operations
	// independently after its own transfer-mode handshake.
	if err = s.c.SonySetContentsTransferMode(ctx); err != nil {
		t.Fatal(err)
	}
	s.transfer = true
	handles := run(Request{Op: "handles"}).([]uint32)
	if len(handles) != 1 {
		t.Fatal(handles)
	}
	item := run(Request{Op: "info", Handle: handles[0]}).(map[string]any)
	if item["size"] != uint64(len(original)) {
		t.Fatal(item)
	}
	got := run(Request{Op: "chunk", Count: uint32(len(original)), Handle: handles[0]}).([]byte)
	if !bytes.Equal(got, original) {
		t.Fatal("original changed")
	}
}
func TestRestrictions(t *testing.T) {
	for _, code := range []uint16{0xdaef, 0xd218, 0xd2c8} {
		f := describe(ptpip.SonyProp{Code: code, Type: 4, Enabled: 1, Writable: true, Form: 2, Settable: []ptpip.SonyValue{{Int: 1}}})
		if len(f.Values) != 0 {
			t.Fatal(f)
		}
	}
}
