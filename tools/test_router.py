#!/usr/bin/env python3
"""Behavioural router tests; fake providers, temporary owner data, no external calls."""
import importlib.util,json,os,pathlib,tempfile,threading,urllib.request,urllib.error
def main():
    os.environ["ROUTER_API_KEY"]="test-key-"+"x"*40;os.environ["PRIMARY_USER_ID"]="owner"
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["ROUTER_STATE"]=tmp+"/state";os.environ["GREVMIND_ROOT"]=tmp
        root=pathlib.Path(tmp);(root/"agent/memories").mkdir(parents=True)
        (root/"agent/SOUL.md").write_text("You are GrevMind.")
        (root/"agent/memories/USER.md").write_text("Grev stated an age of 28 years on 2026-10-25.")
        spec=importlib.util.spec_from_file_location("router",pathlib.Path(__file__).with_name("router.py"))
        m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        for text,route in [("hello","fast"),("write a Python function","coding"),("compare these designs","reasoning"),("remember my preference","memory"),("/code explain this","coding"),("delete a file","fast")]:
            assert m.choose(text)==route,(text,m.choose(text))
        assert m.age_reply("How old am I?")=="You told me you were 28 on 25 October 2026."
        gate=threading.Event()
        def fake(data,route,emit):
            gate.wait(5);emit("Fixture answer")
        m.generate=fake
        server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url="http://127.0.0.1:"+str(server.server_port)
        def request(path,body=None,key=True,owner=None):
            h={"Content-Type":"application/json"}
            if key:h["Authorization"]="Bearer "+os.environ["ROUTER_API_KEY"]
            if owner:h["X-OpenWebUI-User-Id"]=owner
            req=urllib.request.Request(url+path,data=json.dumps(body).encode() if body is not None else None,headers=h)
            try:return urllib.request.urlopen(req,timeout=10)
            except urllib.error.HTTPError as e:return e
        try:
            assert request("/v1/models",key=False).code==401
            assert request("/v1/models",owner="other-user").code==401
            assert json.load(request("/v1/models"))["data"][0]["id"]=="GrevMind-Auto"
            payload={"model":"GrevMind-Auto","messages":[{"role":"user","content":"hello"}],"stream":True}
            bad=dict(payload,tools=[{"name":"shell"}]);assert request("/v1/chat/completions",bad).code==400
            bad=dict(payload,model="unapproved-cloud");assert request("/v1/chat/completions",bad).code==400
            response=request("/v1/chat/completions",payload)
            first=response.readline()
            assert b"choose a local model" in first and not gate.is_set()
            gate.set();remaining=response.read();response.close()
            assert b"Fixture answer" in remaining and b"[DONE]" in remaining
            tasks=json.load(request("/v1/tasks"))["tasks"]
            assert tasks[0]["status"]=="complete"
            payload["stream"]=False
            normal=json.load(request("/v1/chat/completions",payload))
            assert normal["choices"][0]["message"]["content"]=="Fixture answer"
            print("PASS: routing, dated age response, authentication, cross-owner rejection, unapproved model/tool rejection, acknowledgement before provider completion, complete SSE and durable task state")
        finally:gate.set();server.shutdown();server.server_close()
if __name__=="__main__":main()
