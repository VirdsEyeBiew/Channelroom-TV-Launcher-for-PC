from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineUrlRequestInterceptor
from PyQt6.QtCore import QUrlQuery

def advertising_link(url):
    keys={k.lower() for k,_ in QUrlQuery(url).queryItems()}
    if {"zoneid","campaign_id","click_id","cost"} <= keys:return True
    return any(k == "maas_adg_api" or (k == "maas" and v.startswith("maas_adg_")) for k,v in QUrlQuery(url).queryItems())

class ProtectedPage(QWebEnginePage):
    def acceptNavigationRequest(self, url, navigation_type, main_frame):
        if main_frame and (url.toString().split("#",1)[0] == "about:blank" or advertising_link(url) or self.guard.blocked(url.host())):
            return False
        return super().acceptNavigationRequest(url, navigation_type, main_frame)

class Guard(QWebEngineUrlRequestInterceptor):
    def __init__(self,path,parent):
        super().__init__(parent)
        self.block,self.allow=set(),set()
        for line in path.read_text().splitlines():
            if line.endswith("^") and line.startswith(("||","@@||")):
                target=self.allow if line.startswith("@@") else self.block
                target.add(line.split("||",1)[1][:-1])

    def interceptRequest(self,info):
        url=info.requestUrl()
        if info.resourceType()==info.ResourceType.ResourceTypeMainFrame and advertising_link(url):
            info.block(True)
            return
        if self.blocked(url.host()):info.block(True)

    def blocked(self,host):
        parts=host.lower().split(".")
        suffixes=[".".join(parts[i:]) for i in range(len(parts))]
        return bool(self.block.intersection(suffixes) and not self.allow.intersection(suffixes))


