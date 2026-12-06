// Channelroom's installer reserves the runtime subdirectory. Remove its current
// contents, including generated files. Windows paths may exceed MAX_PATH.
package main

import (
	"fmt"
	"os"
	"path/filepath"
	"time"
)

func clean(root string, entireFolder bool) error {
	if !filepath.IsAbs(root) || filepath.Dir(root) == root {
		return fmt.Errorf("invalid installation directory: %s", root)
	}
	info, err := os.Lstat(root)
	if os.IsNotExist(err) {
		return nil
	}
	if err != nil {
		return err
	}
	if !info.IsDir() || info.Mode()&(os.ModeSymlink|os.ModeIrregular) != 0 {
		return fmt.Errorf("invalid installation directory: %s", root)
	}
	path := filepath.Join(root, "runtime")
	if entireFolder {
		path = root
	}
	// os.RemoveAll unlinks a symlink or junction without descending into it.
	for attempt := 0; attempt < 6; attempt++ {
		err = os.RemoveAll(path)
		if err == nil {
			return nil
		}
		time.Sleep(500 * time.Millisecond)
	}
	return err
}

func main() {
	if len(os.Args) != 3 || (os.Args[2] != "runtime" && os.Args[2] != "install-folder") {
		os.Exit(2)
	}
	if err := clean(filepath.Clean(os.Args[1]), os.Args[2] == "install-folder"); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
