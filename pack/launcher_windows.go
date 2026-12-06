package main

import (
 "archive/zip"
 "bytes"
 "crypto/sha256"
 _ "embed"
 "fmt"
 "io"
 "os"
 "os/exec"
 "path/filepath"
 "syscall"
 "unsafe"
)

//go:embed runtime.zip
var payload []byte

func launch() error {
 root:=filepath.Join(os.Getenv("LOCALAPPDATA"),"Channelroom")
 if err:=os.MkdirAll(root,0700);err!=nil{return err}
 sum:=sha256.Sum256(payload)
 dest:=filepath.Join(root,fmt.Sprintf("TVLauncher-%x",sum[:8]))
 if _,err:=os.Stat(filepath.Join(dest,"start.py"));os.IsNotExist(err){
  tmp,err:=os.MkdirTemp(root,"extract-");if err!=nil{return err};defer os.RemoveAll(tmp)
  archive,err:=zip.NewReader(bytes.NewReader(payload),int64(len(payload)));if err!=nil{return err}
  for _,f:=range archive.File{
   if f.FileInfo().IsDir(){continue}
   path:=filepath.Join(tmp,filepath.FromSlash(f.Name))
   if err=os.MkdirAll(filepath.Dir(path),0700);err!=nil{return err}
   src,err:=f.Open();if err!=nil{return err}
   dst,err:=os.Create(path);if err!=nil{src.Close();return err}
   _,copyErr:=io.Copy(dst,src);closeErr:=dst.Close();src.Close()
   if copyErr!=nil{return copyErr};if closeErr!=nil{return closeErr}
  }
  if err=os.Rename(tmp,dest);err!=nil{if _,e:=os.Stat(filepath.Join(dest,"start.py"));e!=nil{return err}}
 }
 cmd:=exec.Command(filepath.Join(dest,"pythonw.exe"),filepath.Join(dest,"start.py"))
 cmd.Dir=dest
 if err:=cmd.Run();err!=nil{return fmt.Errorf("Launcher stopped: %v. See %s",err,filepath.Join(root,"launcher.log"))}
 return nil
}
func main(){
 if err:=launch();err!=nil{
  msg,_:=syscall.UTF16PtrFromString(err.Error());title,_:=syscall.UTF16PtrFromString("Channelroom")
  syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0,uintptr(unsafe.Pointer(msg)),uintptr(unsafe.Pointer(title)),16)
 }
}
