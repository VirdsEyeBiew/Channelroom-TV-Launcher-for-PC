package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"unsafe"
)

// JOBOBJECT_EXTENDED_LIMIT_INFORMATION, Windows x64 ABI.
type basicLimits struct {
	perProcessTime, perJobTime   int64
	flags                        uint32
	minWorkingSet, maxWorkingSet uintptr
	activeProcesses              uint32
	affinity                     uintptr
	priority, scheduling         uint32
}
type extendedLimits struct {
	basic      basicLimits
	ioCounters [6]uint64
	memory     [4]uintptr
}

func launch() error {
	kernel := syscall.NewLazyDLL("kernel32.dll")
	job, _, err := kernel.NewProc("CreateJobObjectW").Call(0, 0)
	if job == 0 {
		return fmt.Errorf("create process group: %w", err)
	}
	// The supervisor is the sole owner of this non-inheritable handle. Windows
	// closes it on normal exit, application crash, or termination in Task Manager.
	limits := extendedLimits{}
	limits.basic.flags = 0x2000 | 0x0800 // KILL_ON_JOB_CLOSE | BREAKAWAY_OK
	ok, _, err := kernel.NewProc("SetInformationJobObject").Call(job, 9, uintptr(unsafe.Pointer(&limits)), unsafe.Sizeof(limits))
	if ok == 0 {
		return fmt.Errorf("configure process group: %w", err)
	}
	self, _ := syscall.GetCurrentProcess()
	ok, _, err = kernel.NewProc("AssignProcessToJobObject").Call(job, uintptr(self))
	if ok == 0 {
		return fmt.Errorf("attach launcher to process group: %w", err)
	}

	exe, err := os.Executable()
	if err != nil {
		return err
	}
	dir := filepath.Join(filepath.Dir(exe), "runtime")
	cmd := exec.Command(filepath.Join(dir, "pythonw.exe"), filepath.Join(dir, "start.py"))
	cmd.Dir = dir
	cmd.Env = append(os.Environ(), "CHANNELROOM_SUPERVISED=1")
	cmd.SysProcAttr = &syscall.SysProcAttr{CreationFlags: 0x08000000}
	return cmd.Run()
}

func main() {
	if err := launch(); err != nil {
		// Tear down helpers before reporting a crashed runtime.
		if e, ok := err.(*exec.ExitError); ok {
			os.Exit(e.ExitCode())
		}
		msg, _ := syscall.UTF16PtrFromString(fmt.Sprintf("Channelroom could not start.\n%v", err))
		title, _ := syscall.UTF16PtrFromString("Channelroom")
		syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(msg)), uintptr(unsafe.Pointer(title)), 16)
	}
}
