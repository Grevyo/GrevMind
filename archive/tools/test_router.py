#!/usr/bin/env python3
"""Behavioural router tests; fake providers, temporary owner data, no external calls."""
import importlib.util,json,os,pathlib,tempfile,threading,urllib.request,urllib.error,sqlite3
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
        for prompt in ("write me a simple calculator i can run through powershell with simple gui","Make a calculator with a GUI","Write a pwsh script","Build a Windows Forms application"):
            assert m.choose(prompt)=="coding",prompt
        assert "qwen2.5-coder:3b" in m.model_status("coding")
        assert "qwen2.5:1.5b" in m.model_status("fast")
        assert "grevmind-agent-64k:latest" in m.model_status("memory")
        assert "no model needed" in m.model_status("memory",profile_lookup=True)
        assert m.background_task({"messages":[{"role":"user","content":"### Task:\nGenerate a short title for this conversation."}]})
        assert not m.background_task({"messages":[{"role":"assistant","content":"### Task: older output"},{"role":"user","content":"hello"}]})
        assert m.choose("I am 28 years old")=="memory"
        assert m.age_reply("Please remember my age is 29") is None
        # A model claiming success is insufficient; verify only the same session's tool result.
        (root/"config").mkdir()
        (root/"config/agent-api.env").write_text("API_SERVER_KEY=fixture")
        with sqlite3.connect(root/"agent/state.db") as c:
            c.execute("create table messages (session_id text,role text,tool_name text,content text)")
            c.execute("insert into messages values (?,?,?,?)",("other-session","tool","memory",json.dumps({"success":True})))
            c.execute("insert into messages values (?,?,?,?)",("this-session","tool","memory",json.dumps({"success":True,"staged":True,"pending_id":"approval-pending"})))
        class FakeResponse:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def __iter__(self):
                yield ("data: "+json.dumps({"choices":[{"delta":{"content":"I saved that permanently."}}]})+"\n").encode()
                yield b"data: [DONE]\n"
        original_request=m.json_request
        m.json_request=lambda *a,**kw:FakeResponse()
        memory_payload={"messages":[{"role":"user","content":"Remember my preference permanently."}],"_grevmind_session":"this-session"}
        memory_output=[]
        m.generate(memory_payload,"memory",memory_output.append)
        assert memory_payload.get("_memory_write_unverified")
        assert "couldn’t verify" in "".join(memory_output)
        assert "I saved that permanently." not in "".join(memory_output)
        with sqlite3.connect(root/"agent/state.db") as c:
            c.execute("insert into messages values (?,?,?,?)",("this-session","tool","memory",json.dumps({"success":True})))
        memory_payload.pop("_memory_write_unverified");memory_output=[]
        m.generate(memory_payload,"memory",memory_output.append)
        assert memory_output==["Saved to your persistent memory."]
        m.json_request=original_request
        def fake_main(data,hint):
            assert not any(key in data for key in ("tools","tool_choice","functions","function_call"))
            return ("Fixture main reply","coding") if hint=="coding" else ("Fixture answer","fast")
        m.main_reply=fake_main
        gate=threading.Event()
        def fake(data,route,emit):
            assert not any(key in data for key in ("tools","tool_choice","functions","function_call"))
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
            gate.set()
            advertised=dict(payload,tools=[{"type":"function","function":{"name":"frontend_tool_"+str(i),"parameters":{"type":"object"}}} for i in range(36)],tool_choice="auto",stream=False)
            assert json.load(request("/v1/chat/completions",advertised))["choices"][0]["message"]["content"]=="Fixture answer"
            advertised["tool_choice"]={"type":"function","function":{"name":"shell"}}
            assert json.load(request("/v1/chat/completions",advertised))["choices"][0]["message"]["content"]=="Fixture answer"
            gate.clear()
            bad=dict(payload,model="unapproved-cloud");assert request("/v1/chat/completions",bad).code==400
            assert m.normalize_messages([{"role":"user","content":[{"type":"text","text":"hello"},{"type":"text","text":"again"}]},{"role":"assistant","content":None}])==[{"role":"user","content":"hello\nagain"}]
            structured={"model":"GrevMind-Auto","messages":[{"role":"user","content":[{"type":"text","text":"hello"}]},{"role":"assistant","content":None}],"tools":[],"tool_choice":"auto","stream":False}
            gate.set()
            assert json.load(request("/v1/chat/completions",structured))["choices"][0]["message"]["content"]=="Fixture answer"
            structured["tool_choice"]="none"
            assert request("/v1/chat/completions",structured).code==200
            image=dict(payload,messages=[{"role":"user","content":[{"type":"image_url","image_url":{"url":"fixture"}}]}])
            assert request("/v1/chat/completions",image).code==400
            gate.clear()
            payload["messages"]=[{"role":"user","content":"Write a Python function"}]
            m.LOCK.acquire()
            response=request("/v1/chat/completions",payload)
            received=b""
            while b"Fixture main reply" not in received:
                received+=response.readline()
            assert not gate.is_set()
            assert m.LOCK.locked()
            m.LOCK.release()
            gate.set();remaining=response.read();response.close()
            assert b"Fixture answer" in remaining and b"[DONE]" in remaining
            assert b"qwen2.5:1.5b" in received
            assert b"qwen2.5-coder:3b" in remaining
            tasks=json.load(request("/v1/tasks"))["tasks"]
            assert tasks[0]["status"]=="complete"
            payload["stream"]=False
            normal=json.load(request("/v1/chat/completions",payload))
            assert normal["choices"][0]["message"]["content"].endswith("Fixture answer")
            print("PASS: routing, owner isolation, caller-tool isolation, real main-reply stage before specialist completion, main reply while worker lock held, complete SSE and durable task state")
        finally:gate.set();server.shutdown();server.server_close()
if __name__=="__main__":main()
