#define COBJMACROS
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdlib.h>
#include <shlwapi.h>
#include <wchar.h>
#include "WebView2.h"
#include "host_iids.h"

typedef int (WINAPI *Notify)(LPCWSTR,LPCWSTR,LONG);
typedef HRESULT (STDAPICALLTYPE *CreateEnv)(LPCWSTR,LPCWSTR,ICoreWebView2EnvironmentOptions*,ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler*);
typedef struct Host Host;
typedef struct { const void *vt; Host *host; } Interface;
struct Host {
    LONG refs;
    HWND parent;
    Notify notify;
    wchar_t *extension;
    UINT64 navigation_id;
    LPWSTR navigation_url;
    BOOL software;
    ICoreWebView2Controller *controller;
    ICoreWebView2 *web;
    Interface opts, opts6, envReady, ctrlReady, extensionReady, enabled;
    Interface nav, source, history, complete, popup, fullscreen, accelerator, message;
    Interface frameCreated, frameMessage, preview;
    IStream *preview_stream;
    wchar_t *preview_path;
};
static ULONG retain(Host *h){return InterlockedIncrement(&h->refs);}
static ULONG release(Host *h){
    LONG n=InterlockedDecrement(&h->refs);
    if(!n){CoTaskMemFree(h->navigation_url);free(h->extension);free(h);}
    return n;
}
static int emit(Host *h,LPCWSTR event,LPCWSTR text,LONG value){
    return h->notify?h->notify(event,text?text:L"",value):0;
}
#define H(p) (((Interface*)(p))->host)
#define CALL(obj,method,...) ((obj)->lpVtbl->method((obj), ##__VA_ARGS__))
#define API __declspec(dllexport)
#define IMPL(type,name) \
 static HRESULT STDMETHODCALLTYPE name##QI(type *self,REFIID iid,void **out){ \
   *out=NULL;if(!IsEqualIID(iid,&IID_IUnknown)&&!IsEqualIID(iid,&hostiid_##type))return E_NOINTERFACE; \
   *out=self;retain(H(self));return S_OK;} \
 static ULONG STDMETHODCALLTYPE name##Add(type *self){return retain(H(self));} \
 static ULONG STDMETHODCALLTYPE name##Rel(type *self){return release(H(self));}
#define HANDLER(type,name,...) \
 IMPL(type,name) \
 static HRESULT STDMETHODCALLTYPE name##Invoke(type *self,__VA_ARGS__); \
 static type##Vtbl name##Vtbl={name##QI,name##Add,name##Rel,name##Invoke}; \
 static HRESULT STDMETHODCALLTYPE name##Invoke(type *self,__VA_ARGS__)
#define INIT(h,name) ((h)->name=(Interface){&name##Vtbl,h})
#define AS(type,h,name) ((type*)&(h)->name)
static HRESULT optionsQuery(Host *h,REFIID iid,void **out){
    *out=NULL;
    if(IsEqualIID(iid,&IID_IUnknown)||IsEqualIID(iid,&hostiid_ICoreWebView2EnvironmentOptions))*out=&h->opts;
    else if(IsEqualIID(iid,&hostiid_ICoreWebView2EnvironmentOptions6))*out=&h->opts6;
    else return E_NOINTERFACE;
    retain(h);return S_OK;
}
#define OPTIONS(t) \
 static HRESULT STDMETHODCALLTYPE t##QI(t *s,REFIID id,void **out){return optionsQuery(H(s),id,out);} \
 static ULONG STDMETHODCALLTYPE t##Add(t *s){return retain(H(s));} \
 static ULONG STDMETHODCALLTYPE t##Rel(t *s){return release(H(s));}
typedef ICoreWebView2EnvironmentOptions Opt;
typedef ICoreWebView2EnvironmentOptions6 Opt6;
OPTIONS(Opt) OPTIONS(Opt6)
static HRESULT STDMETHODCALLTYPE empty(Opt *s,LPWSTR *out){*out=NULL;return S_OK;}
static HRESULT STDMETHODCALLTYPE arguments(Opt *s,LPWSTR *out){
    LPCWSTR args=H(s)->software ? L"--disable-gpu --autoplay-policy=no-user-gesture-required"
                                : L"--autoplay-policy=no-user-gesture-required";
    size_t bytes=(wcslen(args)+1)*sizeof(WCHAR);
    *out=CoTaskMemAlloc(bytes);
    if(!*out)return E_OUTOFMEMORY;
    memcpy(*out,args,bytes);return S_OK;
}
static HRESULT STDMETHODCALLTYPE targetVersion(Opt *s, LPWSTR *out){
    static const WCHAR version[] = L"143.0.3650.58";
    if (!out) return E_POINTER;
    *out = CoTaskMemAlloc(sizeof(version));
    if (!*out) return E_OUTOFMEMORY;
    memcpy(*out, version, sizeof(version));
    return S_OK;
}
static HRESULT STDMETHODCALLTYPE putString(Opt *s,LPCWSTR v){return E_NOTIMPL;}
static HRESULT STDMETHODCALLTYPE noSSO(Opt *s,BOOL *v){*v=FALSE;return S_OK;}
static HRESULT STDMETHODCALLTYPE putBool(Opt *s,BOOL v){return E_NOTIMPL;}
static HRESULT STDMETHODCALLTYPE extensionsEnabled(Opt6 *s,BOOL *v){*v=TRUE;return S_OK;}
static HRESULT STDMETHODCALLTYPE putEnabled(Opt6 *s,BOOL v){return E_NOTIMPL;}
static ICoreWebView2EnvironmentOptionsVtbl optsVtbl={OptQI,OptAdd,OptRel,arguments,putString,empty,putString,targetVersion,putString,noSSO,putBool};
static ICoreWebView2EnvironmentOptions6Vtbl opts6Vtbl={Opt6QI,Opt6Add,Opt6Rel,extensionsEnabled,putEnabled};

HANDLER(ICoreWebView2NavigationStartingEventHandler,nav,ICoreWebView2 *web,ICoreWebView2NavigationStartingEventArgs *args){
    LPWSTR url=NULL;if(SUCCEEDED(CALL(args,get_Uri,&url))){
        if(emit(H(self),L"starting",url,0))CALL(args,put_Cancel,TRUE);
        else {
            CALL(args,get_NavigationId,&H(self)->navigation_id);
            CoTaskMemFree(H(self)->navigation_url);
            H(self)->navigation_url=url;
            return S_OK;
        }
        CoTaskMemFree(url);
    }return S_OK;
}
HANDLER(ICoreWebView2SourceChangedEventHandler,source,ICoreWebView2 *web,ICoreWebView2SourceChangedEventArgs *args){
    BOOL newDocument=TRUE;CALL(args,get_IsNewDocument,&newDocument);
    LPWSTR url=NULL;if(SUCCEEDED(CALL(web,get_Source,&url))){emit(H(self),L"source",url,newDocument);CoTaskMemFree(url);}return S_OK;
}
HANDLER(ICoreWebView2HistoryChangedEventHandler,history,ICoreWebView2 *web,IUnknown *args){
    BOOL back=FALSE,forward=FALSE;CALL(web,get_CanGoBack,&back);CALL(web,get_CanGoForward,&forward);
    emit(H(self),L"history",NULL,(back?1:0)|(forward?2:0));return S_OK;
}
HANDLER(ICoreWebView2NavigationCompletedEventHandler,complete,ICoreWebView2 *web,ICoreWebView2NavigationCompletedEventArgs *args){
    COREWEBVIEW2_WEB_ERROR_STATUS error = COREWEBVIEW2_WEB_ERROR_STATUS_UNKNOWN;
    BOOL success = FALSE;
    int status = 0;
    ICoreWebView2NavigationCompletedEventArgs2 *http = NULL;
    if(SUCCEEDED(CALL(args,QueryInterface,&IID_ICoreWebView2NavigationCompletedEventArgs2,(void**)&http))){
        CALL(http,get_HttpStatusCode,&status);
        CALL(http,Release);
    }
    CALL(args,get_IsSuccess,&success);
    CALL(args,get_WebErrorStatus,&error);
    BOOL unavailable = status==404 || status==410 || status>=500 ||
        (!success && (error==COREWEBVIEW2_WEB_ERROR_STATUS_HOST_NAME_NOT_RESOLVED ||
         error==COREWEBVIEW2_WEB_ERROR_STATUS_CANNOT_CONNECT || error==COREWEBVIEW2_WEB_ERROR_STATUS_TIMEOUT ||
         error==COREWEBVIEW2_WEB_ERROR_STATUS_CONNECTION_RESET));
    UINT64 id=0;
    CALL(args,get_NavigationId,&id);
    if(id==H(self)->navigation_id)emit(H(self),L"complete",H(self)->navigation_url,
        unavailable ? 1 : !success && status == 0 ? 2 : 0);
    return S_OK;
}
HANDLER(ICoreWebView2NewWindowRequestedEventHandler,popup,ICoreWebView2 *web,ICoreWebView2NewWindowRequestedEventArgs *args){
    BOOL activated = FALSE;
    LPWSTR uri = NULL;
    if(SUCCEEDED(CALL(args,get_IsUserInitiated,&activated)) && activated &&
       SUCCEEDED(CALL(args,get_Uri,&uri)) && uri){
        emit(H(self),L"open-link",uri,0);
        CoTaskMemFree(uri);
    }
    return CALL(args,put_Handled,TRUE);
}
HANDLER(ICoreWebView2ContainsFullScreenElementChangedEventHandler,fullscreen,ICoreWebView2 *web,IUnknown *args){
    BOOL full=FALSE;CALL(web,get_ContainsFullScreenElement,&full);emit(H(self),L"fullscreen",NULL,full);return S_OK;
}
HANDLER(ICoreWebView2AcceleratorKeyPressedEventHandler,accelerator,ICoreWebView2Controller *ctrl,ICoreWebView2AcceleratorKeyPressedEventArgs *args){
    COREWEBVIEW2_KEY_EVENT_KIND kind;UINT key=0;
    CALL(args,get_KeyEventKind,&kind);CALL(args,get_VirtualKey,&key);
    if(kind==COREWEBVIEW2_KEY_EVENT_KIND_KEY_DOWN||kind==COREWEBVIEW2_KEY_EVENT_KIND_SYSTEM_KEY_DOWN){
        BOOL ctrlDown=GetKeyState(VK_CONTROL)<0,altDown=GetKeyState(VK_MENU)<0;
        if(key==VK_ESCAPE&&!ctrlDown&&!altDown&&GetKeyState(VK_SHIFT)>=0){
            if(emit(H(self),L"escape",NULL,0))CALL(args,put_Handled,TRUE);
        }else if((ctrlDown&&key=='L')||((ctrlDown||altDown)&&key==VK_HOME)){
            CALL(args,put_Handled,TRUE);emit(H(self),L"shortcut",NULL,key);
        }
    }return S_OK;
}
static void finish_preview(Host *h, HRESULT hr){
    if(SUCCEEDED(hr) && h->preview_stream && h->preview_path){
        IStream *file=NULL;
        LARGE_INTEGER start={0};
        STATSTG info;
        hr=IStream_Stat(h->preview_stream,&info,STATFLAG_NONAME);
        if(SUCCEEDED(hr)) hr=IStream_Seek(h->preview_stream,start,STREAM_SEEK_SET,NULL);
        if(SUCCEEDED(hr)) hr=SHCreateStreamOnFileEx(h->preview_path,STGM_CREATE|STGM_WRITE|STGM_SHARE_EXCLUSIVE,
                                                   FILE_ATTRIBUTE_TEMPORARY,TRUE,NULL,&file);
        if(SUCCEEDED(hr)) hr=IStream_CopyTo(h->preview_stream,file,info.cbSize,NULL,NULL);
        if(file) IStream_Release(file);
    }
    if(h->preview_stream) IStream_Release(h->preview_stream);
    h->preview_stream=NULL;
    if(h->preview_path){
        if(SUCCEEDED(hr)) emit(h,L"preview",h->preview_path,0);
        DeleteFileW(h->preview_path);
        free(h->preview_path);
        h->preview_path=NULL;
    }
}
HANDLER(ICoreWebView2CapturePreviewCompletedHandler,preview,HRESULT hr){
    finish_preview(H(self),hr);
    return S_OK;
}
static void capture_preview(Host *h,LPCWSTR path){
    if(h->preview_path || !path) return;
    LPWSTR title=NULL;
    if(SUCCEEDED(CALL(h->web,get_DocumentTitle,&title))){
        emit(h,L"title",title,0);
        CoTaskMemFree(title);
    }
    h->preview_path=_wcsdup(path);
    if(!h->preview_path) return;
    HRESULT hr=CreateStreamOnHGlobal(NULL,TRUE,&h->preview_stream);
    if(SUCCEEDED(hr)) hr=CALL(h->web,CapturePreview,COREWEBVIEW2_CAPTURE_PREVIEW_IMAGE_FORMAT_JPEG,
                              h->preview_stream,AS(ICoreWebView2CapturePreviewCompletedHandler,h,preview));
    if(FAILED(hr)) finish_preview(h,hr);
}
static HRESULT media(Host *h,ICoreWebView2WebMessageReceivedEventArgs *args){
    LPWSTR json=NULL;
    if(SUCCEEDED(CALL(args,get_WebMessageAsJson,&json))){emit(h,L"media",json,0);CoTaskMemFree(json);}
    return S_OK;
}
HANDLER(ICoreWebView2WebMessageReceivedEventHandler,message,ICoreWebView2 *web,ICoreWebView2WebMessageReceivedEventArgs *args){return media(H(self),args);}
HANDLER(ICoreWebView2FrameWebMessageReceivedEventHandler,frameMessage,ICoreWebView2Frame *frame,ICoreWebView2WebMessageReceivedEventArgs *args){return media(H(self),args);}
HANDLER(ICoreWebView2FrameCreatedEventHandler,frameCreated,ICoreWebView2 *web,ICoreWebView2FrameCreatedEventArgs *args){
    ICoreWebView2Frame *frame=NULL;ICoreWebView2Frame2 *v2=NULL;EventRegistrationToken t;
    if(SUCCEEDED(CALL(args,get_Frame,&frame))){
        if(SUCCEEDED(CALL(frame,QueryInterface,&hostiid_ICoreWebView2Frame2,(void**)&v2))){
            CALL(v2,add_WebMessageReceived,AS(ICoreWebView2FrameWebMessageReceivedEventHandler,H(self),frameMessage),&t);CALL(v2,Release);
        }CALL(frame,Release);
    }return S_OK;
}
static HRESULT finish(Host *h,LPCWSTR stage,HRESULT hr){
    emit(h,FAILED(hr)?L"error":L"ready",stage,hr);return S_OK;
}
HANDLER(ICoreWebView2BrowserExtensionEnableCompletedHandler,enabled,HRESULT hr){return finish(H(self),L"Enable AdGuard",hr);}
HANDLER(ICoreWebView2ProfileAddBrowserExtensionCompletedHandler,extensionReady,HRESULT hr,ICoreWebView2BrowserExtension *ext){
    Host *h=H(self);if(!h->notify)return S_OK;
    if(SUCCEEDED(hr)&&ext){
        BOOL active=FALSE;hr=CALL(ext,get_IsEnabled,&active);
        if(SUCCEEDED(hr)&&!active){
            hr=CALL(ext,Enable,TRUE,AS(ICoreWebView2BrowserExtensionEnableCompletedHandler,h,enabled));
            if(SUCCEEDED(hr))return S_OK;
        }
    }return finish(h,L"Load AdGuard",hr);
}
static HRESULT configure(Host *h){
    EventRegistrationToken tok;ICoreWebView2 *web=h->web;HRESULT hr;
#define ON(obj,event,type,field) do{hr=CALL(obj,add_##event,AS(type,h,field),&tok);if(FAILED(hr))return hr;}while(0)
    ON(web,NewWindowRequested,ICoreWebView2NewWindowRequestedEventHandler,popup);
    ON(web,NavigationStarting,ICoreWebView2NavigationStartingEventHandler,nav);
    ON(web,SourceChanged,ICoreWebView2SourceChangedEventHandler,source);
    ON(web,HistoryChanged,ICoreWebView2HistoryChangedEventHandler,history);
    ON(web,NavigationCompleted,ICoreWebView2NavigationCompletedEventHandler,complete);
    ON(web,ContainsFullScreenElementChanged,ICoreWebView2ContainsFullScreenElementChangedEventHandler,fullscreen);
    ON(web,WebMessageReceived,ICoreWebView2WebMessageReceivedEventHandler,message);
    ON(h->controller,AcceleratorKeyPressed,ICoreWebView2AcceleratorKeyPressedEventHandler,accelerator);
    ICoreWebView2_4 *v4=NULL;
    if(SUCCEEDED(CALL(web,QueryInterface,&hostiid_ICoreWebView2_4,(void**)&v4))){
        CALL(v4,add_FrameCreated,AS(ICoreWebView2FrameCreatedEventHandler,h,frameCreated),&tok);CALL(v4,Release);
    }
    static const WCHAR player_keys[] =
#include "player_keys.h"
    ;
    hr=CALL(web,AddScriptToExecuteOnDocumentCreated,player_keys,NULL);
    if(FAILED(hr))return hr;
    ICoreWebView2_13 *v13=NULL;ICoreWebView2Profile *profile=NULL;ICoreWebView2Profile7 *p7=NULL;
    hr=CALL(web,QueryInterface,&hostiid_ICoreWebView2_13,(void**)&v13);
    if(SUCCEEDED(hr)){hr=CALL(v13,get_Profile,&profile);CALL(v13,Release);}
    if(SUCCEEDED(hr)){hr=CALL(profile,QueryInterface,&hostiid_ICoreWebView2Profile7,(void**)&p7);CALL(profile,Release);}
    if(SUCCEEDED(hr)){hr=CALL(p7,AddBrowserExtension,h->extension,AS(ICoreWebView2ProfileAddBrowserExtensionCompletedHandler,h,extensionReady));CALL(p7,Release);}
    return hr;
}
HANDLER(ICoreWebView2CreateCoreWebView2ControllerCompletedHandler,ctrlReady,HRESULT hr,ICoreWebView2Controller *ctrl){
    Host *h=H(self);if(!h->notify){if(ctrl)CALL(ctrl,Close);return S_OK;}
    if(SUCCEEDED(hr)&&ctrl){
        h->controller=ctrl;CALL(ctrl,AddRef);
        RECT r;GetClientRect(h->parent,&r);CALL(ctrl,put_Bounds,r);
        hr=CALL(ctrl,get_CoreWebView2,&h->web);if(SUCCEEDED(hr))hr=configure(h);
    }
    if(FAILED(hr))finish(h,L"Create embedded controller",hr);return S_OK;
}
HANDLER(ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler,envReady,HRESULT hr,ICoreWebView2Environment *env){
    Host *h=H(self);if(!h->notify)return S_OK;
    if(SUCCEEDED(hr)&&env)hr=CALL(env,CreateCoreWebView2Controller,h->parent,AS(ICoreWebView2CreateCoreWebView2ControllerCompletedHandler,h,ctrlReady));
    if(FAILED(hr))finish(h,L"Start WebView2 runtime",hr);return S_OK;
}

API HRESULT WINAPI cr_create(HWND parent,CreateEnv create,LPCWSTR data,LPCWSTR extension,BOOL software,Notify notify,Host **out){
    Host *h=calloc(1,sizeof(*h));*out=NULL;if(!h)return E_OUTOFMEMORY;
    h->refs=1;h->parent=parent;h->extension=_wcsdup(extension);h->software=software;h->notify=notify;
    if(!h->extension){release(h);return E_OUTOFMEMORY;}
    INIT(h,preview);INIT(h,opts);INIT(h,opts6);INIT(h,envReady);INIT(h,ctrlReady);INIT(h,extensionReady);INIT(h,enabled);
    INIT(h,nav);INIT(h,source);INIT(h,history);INIT(h,complete);INIT(h,popup);INIT(h,fullscreen);INIT(h,accelerator);
    INIT(h,message);INIT(h,frameCreated);INIT(h,frameMessage);
    HRESULT hr=create(NULL,data,AS(ICoreWebView2EnvironmentOptions,h,opts),AS(ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler,h,envReady));
    if(FAILED(hr)){release(h);return hr;}*out=h;return S_OK;
}
API void WINAPI cr_view(Host *h,BOOL visible){
    if(!h||!h->controller)return;
    RECT r;GetClientRect(h->parent,&r);CALL(h->controller,put_Bounds,r);CALL(h->controller,put_IsVisible,visible);
}
API void WINAPI cr_command(Host *h,int cmd,LPCWSTR url){
    if(!h||!h->web)return;
    if(cmd==12){
        ICoreWebView2Settings *settings=NULL;
        ICoreWebView2Settings4 *passwords=NULL;
        HRESULT hr=CALL(h->web,get_Settings,&settings);
        if(SUCCEEDED(hr)&&settings){
            hr=CALL(settings,QueryInterface,&IID_ICoreWebView2Settings4,(void**)&passwords);
            CALL(settings,Release);
        }
        if(SUCCEEDED(hr)&&passwords){
            BOOL enabled=url&&wcscmp(url,L"on")==0;
            hr=CALL(passwords,put_IsPasswordAutosaveEnabled,enabled);
            if(SUCCEEDED(hr))hr=CALL(passwords,get_IsPasswordAutosaveEnabled,&enabled);
            CALL(passwords,Release);
            emit(h,L"password-saving",NULL,FAILED(hr)?-1:enabled);
        }else emit(h,L"password-saving",NULL,-1);
        return;
    }
    if(cmd==10 || cmd==11 || cmd==13){
        LPCWSTR method = cmd==10 ? L"Input.insertText" : cmd==11 ? L"Input.dispatchKeyEvent" : L"Input.dispatchMouseEvent";
        CALL(h->web,CallDevToolsProtocolMethod,method,url,NULL);
        return;
    }
    switch(cmd){case 9:CALL(h->web,ExecuteScript,url,NULL);break;case 8:CALL(h->web,PostWebMessageAsJson,url);break;case 7:capture_preview(h,url);break;case 6:CALL(h->controller,MoveFocus,COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC);break;case 0:CALL(h->web,Navigate,url);break;case 1:CALL(h->web,Stop);break;case 2:CALL(h->web,GoBack);break;case 3:CALL(h->web,GoForward);break;case 4:CALL(h->web,Reload);break;case 5:CALL(h->web,ExecuteScript,L"if(document.fullscreenElement) document.exitFullscreen()",NULL);break;}
}
API void WINAPI cr_close(Host *h){
    if(!h)return;h->notify=NULL;
    if(h->controller)CALL(h->controller,Close);
    if(h->web)CALL(h->web,Release);
    if(h->controller)CALL(h->controller,Release);
    release(h);
}
