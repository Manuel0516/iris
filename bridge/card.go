package main

import (
	"bytes"
	"context"
	"errors"
	"github.com/knallli/alpha2go/ptpip"
	"slices"
)

// No thumbnail operations. Read only the original object in bounded chunks.
func (s *Session) card(ctx context.Context, r Request) (any, error) {
	c := s.c
	switch r.Op {
	case "handles":
		ids, err := c.GetStorageIDs(ctx)
		if err != nil {
			return nil, err
		}
		if !slices.Contains(ids, 0x10001) {
			return nil, errors.New("card unavailable; use Smartphone Connect, not PC Remote")
		}
		return c.GetObjectHandles(ctx, 0x10001, 0, 0)
	case "info":
		p, err := c.GetObjectInfo(ctx, r.Handle)
		if err != nil {
			return nil, err
		}
		if p.StorageID != 0x10001 || p.IsFolder() {
			return nil, nil
		}
		size := uint64(p.CompressedSize)
		if size == 0xffffffff || size == 0 {
			props, err := c.GetObjectPropList(ctx, r.Handle, 0, 0xdc04, 0, 0)
			if err != nil {
				return nil, err
			}
			if len(props) != 1 || props[0].Value.Int <= 0 {
				return nil, errors.New("original size is unknown")
			}
			size = uint64(props[0].Value.Int)
		}
		return map[string]any{"name": p.Filename, "size": size, "handle": r.Handle, "date": p.CaptureDate}, nil
	case "chunk":
		if r.Count == 0 || r.Count > 1048576 {
			return nil, errors.New("invalid chunk")
		}
		var b bytes.Buffer
		var err error
		if slices.Contains(s.info.Operations, ptpip.OpSonyGetPartialLargeObject) {
			_, err = c.SonyGetPartialLargeObject(ctx, r.Handle, int64(r.Offset), r.Count, &b)
		} else if r.Offset+uint64(r.Count) <= 1<<32 && slices.Contains(s.info.Operations, 0x101b) {
			_, err = c.GetPartialObject(ctx, r.Handle, uint32(r.Offset), r.Count, &b)
		} else {
			return nil, errors.New("no supported offset for this file; original not copied")
		}
		if err != nil {
			return nil, err
		}
		if b.Len() != int(r.Count) {
			return nil, errors.New("short card read")
		}
		return b.Bytes(), nil
	}
	return nil, errors.New("not available in transfer mode")
}
