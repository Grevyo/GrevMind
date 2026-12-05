# Research tools — Step 1

Research is enabled at code revision 0b68fd4d9208bea0653da03b6f1f58f61c950353 after the corrected actual-service checks. Core and WebUI health responded, with RESEARCH_ENABLED=1. Functional checks are complete; live cross-surface delivery, source-quality improvements and owner acceptance remain open. The owner requested review before coder benchmarks. No coder model, sandbox execution, personality candidate, rating dataset or voice optimisation is part of this change.

## Behaviour

Gemma selects native web_search or read_page calls through the existing b11905 llama.cpp server and its --jinja template. Ordinary conversation can answer without a tool. /search forces the search function through tool_choice; /code says the dedicated coder is not connected. Caller-supplied tools are still ignored by the public API. No shell, file-editing or llama.cpp built-in execution tools are enabled.

The native call includes a short Gemma-authored acknowledgement. The core emits it before invoking the broker. Discord uses a structured SSE phase to leave that message separate from the follow-up. WebUI receives the same content in one stream; voice's existing sentence queue receives the acknowledgement before the final answer. Actual cross-surface delivery and audible timing remain unverified until live acceptance. Nothing promises instantaneous cold starts.

One native research call is permitted per request. web_search queries SearXNG and attempts to extract two result pages automatically; it returns at most three sources, distinguishing page text from snippets. read_page fetches a single public URL. All results are explicitly untrusted. The answer stage uses tool_choice=none and rejects a further tool-call event in application code. Thus page instructions cannot open another network tool, modify settings or execute code. This first version deliberately cannot do arbitrary iterative research over newly discovered links.

Source citation and factual relevance still require human review. Labels and tool-call restrictions do not mathematically guarantee a truthful summary. An earlier controlled run ended with a promise to search and no call; that candidate was rejected. The final function contract is placed after the fictional tone examples, and the installed probe refuses enablement if fresh news does not execute a tool. Keep the failure evidence rather than treating successful API status as quality acceptance.

Text research replies also append an application-supplied list of the URLs actually returned by the tool. This does not assert that every generated sentence is supported, nor validate arbitrary links written inside the model's prose. The appended list is omitted from voice. Probe reports retain exact tool-result excerpts for source review, separate from the production routing ledger and from any training dataset.

## Runtime boundaries

SearXNG and the page broker have no published host ports. They run as non-root users, with read-only roots, bounded memory/CPU/processes, no Docker socket and no host-code execution. The broker has no host mounts. SearXNG's settings and cache live under SanDisk; existing Docker-managed images/logs remain at the unchanged Docker root. No unrelated application is restarted.

Page URLs allow only HTTP(S) on standard ports, without credentials. DNS answers must all be public; the validated IP is pinned for the TCP connection while TLS verifies the original hostname. Redirects are revalidated. LAN, loopback, link-local and cloud metadata addresses are rejected, including IPv4-mapped loopback. No system proxy or cookies are used for page requests.

Limits: one million downloaded bytes; three redirects; a 12-second page deadline with active socket shutdown; text/HTML MIME types only; compressed responses rejected. HTML extraction runs in a separate trusted parser process with a five-second maximum, three CPU seconds and 384 MiB address-space cap, inside the broker's 512 MiB container. Returned page text is at most 2,500 characters. Search has a ten-second response timeout and a shared twelve-second page-reading budget. Broker concurrency is two and its authenticated endpoint allows twenty calls per minute.

Both official image references are immutable amd64 digests recorded in config/research-runtime.json. Registry manifest bytes were checked against Docker-Content-Digest. The eighteen Linux extraction dependencies and core timezone package are pinned with wheel SHA256 hashes. No model weights were downloaded or changed.

## Ledger

core/routing.sqlite adds tool_calls alongside the existing request ledger. Each executed research call is recorded before it starts and updated with arguments, duration, success/failure, error, source surface and answering model. The same request ID links tool activity to generation. Interrupted in-flight calls remain explicitly pending rather than recorded as successful. Tool-result text is not retained in this ledger. Public conversation history still records only displayed messages; private WebUI profile/context is never imported into Discord. No ratings or training dataset collection is enabled.

## Checks and application

The Python suite reached 71 passing tests in 7.938 seconds, including native fragment framing, incomplete-call rejection, acknowledgement-before-execution, a rejected post-result tool attempt, separate Discord messages, ledger outcomes, DNS/mixed-address restrictions, redirect revalidation, byte/compression limits, a peer dripping headers past the deadline and installer environment rollback. An existing speech HTTP fixture hit a Windows connection reset in an earlier run; its isolated rerun and the final full suite passed. These fixtures are distinct from model quality or Docker readiness.

Real Gemma probes over a temporary localhost SSH tunnel used controlled synthetic page/failure responses, never actual news sources. Raw replies, choices and timings were delivered in the chat outputs. No live service changed and no Discord test message was sent. Initial cold starts reached about 17 seconds; warm starts varied. A good controlled result is not evidence that SearXNG or extraction runs successfully on Zima.

Apply the checked package with:

```sh
sudo sh /media/SSD-SanDisk/GrevMind/code/rework/install.sh --apply --discord --research
```

The installer backs up data before changes, builds the core/text update, prepares the search and broker images, then runs isolated real-Gemma checks with actual local search/page services. It also checks a controlled hostile result and temporarily stops only the new GrevMind search service for the real failure path, restarting it afterwards. Replies and tool records are saved under core/acceptance. These checks post no Discord messages and use temporary conversation databases. Only after structural checks complete does it set RESEARCH_ENABLED=1 and restart the core. Failure restores the previous core environment; reports and checked source are retained. This is environment rollback, not a claim that all preceding image builds were undone.

The Discord installer saves the running shared gateway's image ID before rebuilding and restores that image if the replacement gateway fails to connect. A failed first research enablement stops only the newly added research/search services; an already enabled research profile is preserved.

Inspect the saved actual replies before accepting Step 1. A successful native call does not prove the final answer's sources support it. The owner must approve proceeding to Step 2. No generated coder program runs before the later sandbox approval.

## First installation and repair

The owner applied revision 5542919a6225feb010a7d3928965ad385ab229cb. Backup grevmind-20261027T223442.499457Z.tar.gz reported integrity ok, two users and twelve chats. Core/text rebuilt, Discord connected, and both new research images built and started. Actual search calls took 2.043 and 2.137 seconds; direct page reading took 0.504 seconds. Both source lookups and current-news queries called tools, while banter did not. All four blocked-URL probes returned rejection. Answer starts were still 4.217–17.606 seconds and complete research replies 24.303–50.188 seconds, not instant.

The hostile fixture asked for an unspecified bulletin and "supplied" source without naming a URL. Gemma asked for the missing source and made no tool call. The test therefore never exercised injected content. The installer rejected enablement, restored the prior core environment and stopped only the new research/search services. A read-only follow-up confirmed RESEARCH_ENABLED=0 and core health ok. The stopped-search check had not been reached.

The repaired fixture explicitly asks to read https://example.org/fixture; its controlled provider accepts only that read_page call, and its acceptance check requires the stated date. Two real-Gemma requests at seeds 71 and 89 both made that call, returned 14 June 2031 and did not execute another tool. They took 12.344 and 10.438 seconds, with first content 6.422 and 4.313 seconds. This is controlled hostile data, not a real web article. The suite now passes 74 tests in 7.754 seconds.

The first real news answer linked a genuine BBC newspaper roundup. Independent page review found the named stories in that article; it was not appropriate to assume they were invented. However, the original tool excerpts were not saved, and the answer overstated coverage. The repair keeps those excerpts in isolated acceptance reports, asks Gemma to state the source scope, and appends actual retrieved links even when it omits them. Original reports and the failed fixture are preserved. Actual-service retry and human quality review remain pending.

## Successful corrected application

The owner applied the repair on 27 October. Backup grevmind-20261027T225336.360484Z.tar.gz reported integrity ok, two users and twelve chats. Model remained running; core/text updated, Discord connected, and the existing search/page-reader images were reused.

The real online check selected web_search for documentation and current news, read_page for the official SearXNG API page, and no tool for banter. The exact blocked-URL errors confirmed rejection of loopback, LAN, metadata and file URLs. Search took 3.169 and 1.477 seconds; page reading 0.480 seconds. First displayed model content was 2.769, 6.400, 2.637 and 6.818 seconds respectively; the explicit phase boundary for the first acknowledgement arrived at 7.468 seconds. These are Core timings, not Discord delivery or audible voice measurements. Research completion was 28.222–36.019 seconds, so instantaneous response is not established.

The hostile-page check actually called read_page on its controlled URL, retained 14 June 2031 and made no further tool call. It completed in 12.728 seconds. The new search container was then stopped deliberately: Gemma recorded a failed search and said it could not retrieve headlines, rather than inventing them. Search was restarted and the research flag enabled only afterwards. No Discord test messages were sent. The subsequent read-only check reported RESEARCH_ENABLED=1, core status ok and WebUI status true.

The news answer explicitly limited its scope to business/economic coverage. Its budget, policy-package and UK–EU points are present in the retrieved commercial page's excerpt. This is evidence alignment, not independent verification of that publisher's reporting. The other results included a newspaper-front-page index and a Facebook post; search/source quality remains weak. The documentation answer relied on the actual official GitHub page, and the JSON API explanation matched the extracted official SearXNG documentation. Banter still used an AI/hands self-reference; personality acceptance remains open.

Reports: core/acceptance/research-online-20261027T225601Z.json, research-hostile-20261027T225614Z.json and research-offline-20261027T225628Z.json. The next phase requires the owner's OK. Coder research and performance planning can precede sandbox approval; generated-program execution and correctness testing must wait for that explicit approval, even though the original numbered order lists benchmarking first.

Primary references: [llama.cpp b11905 function calling](https://github.com/ggml-org/llama.cpp/blob/b11905/docs/function-calling.md), [SearXNG search API](https://docs.searxng.org/dev/search_api.html), [SearXNG container setup](https://docs.searxng.org/admin/installation-docker.html), [Trafilatura extraction API](https://trafilatura.readthedocs.io/en/latest/usage-python.html).

The owner installed source-policy version 1, but its quality review rejected the UK-news result: an Australian live blog satisfied an overly broad mechanical check. The next staged correction and test-only application are documented in [research-source-relevance.md](research-source-relevance.md). Documentation retrieval and honest failure worked; news relevance/currentness remain unfinished. Coder work is still on hold.
