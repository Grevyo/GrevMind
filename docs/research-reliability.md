# Research reliability candidate

Status: the owner completed the actual-image test-only run successfully. The saved answers were reviewed against their retrieved excerpts; the repair remains unpromoted. See [reviewed promotion](research-reviewed-promotion.md) for the exact tested images and remaining limits. Coder work remains on hold. Earlier design/pre-test evidence below is retained.

## Failed test-only run

The owner ran --apply --verify-only. Backup grevmind-20261028T000934.331173Z.tar.gz passed integrity checks (two users, twelve chats). The candidate report research-sources-20261028T001104Z.json recorded news engine parsing/HTTP failures, CAPTCHA and rate limits. News retrieval correctly failed rather than returning foreign material. General documentation search worked; the direct page request only promised to look and made no call. The gate rejected the run, removed its candidate container and did not promote images. Live core health subsequently responded OK.

The broker reported policy version 1 while the staged/archived publisher registry contained version 2 and matched its manifest. The precise cause was not established. Treat this as a provenance discrepancy, not proof the intended image files ran. Candidate image files are now compared directly with staged SHA256 hashes before generation, and candidate health must report the expected policy version. Source archives use commit-time file timestamps instead of constant zero timestamps so build-context changes can be observed reliably; this is a precaution, not a diagnosis of the discrepancy.

## Native actions, not promises

Gemma must choose answer_directly, web_search or read_page as a native action. The runtime is asked to require one, but the application validates completion itself; plain prose is discarded, retried once and then rejected if no action arrives. No regular expression classifies user questions. Selection output is capped at 256 tokens; normal generation retains the production budget. Research acknowledgement is displayed only after its native call validates and before the broker executes.

answer_directly is an internal declaration, not external research. The actual answer streams afterwards with tools disabled, and the selected action is recorded in the routing reason. Real external calls retain their tool-ledger entry. Retrieved data cannot request a second action: post-result tool calls remain prohibited. Explicit /search still selects web_search; /code honestly reports the unavailable coder.

Exact source text, dates and reading status remain available to Gemma. Duplicated search snippets beside an extracted article and transport/ranking diagnostics are omitted from the model payload to save context. Original tool responses remain in private acceptance reports. This is deterministic field selection, not a generated summary or permission to invent missing details.

## Publisher discovery when search engines are unavailable

For a broad UK briefing, Gemma explicitly selects news_scope=headlines with purpose=news and region=GB. The same web_search broker obtains current entries from the fixed BBC UK and Guardian UK publisher feeds, then reads article pages under the existing limits. Specific-topic and general research use news_scope=topic and SearXNG; they never substitute unrelated headline feeds. Other-region/global news keeps the existing search path. No paid API or external AI is involved.

Only two fixed public feed endpoints are allowed. Fetches retain public DNS/IP pinning, redirect checks, byte/time limits and no proxy/cookie use. XML MIME types are enabled only for the fixed-feed fetcher; read_page retains its existing HTML/plain-text policy. The bounded RSS parser rejects DTD/entity declarations, including UTF-16 declarations, does not resolve external entities and limits input, nesting, item and field sizes. Feed content remains untrusted data. Article URLs must still pass the publisher and public-address restrictions.

RSS discovery supplies publication dates and UK-section provenance, never an article-read claim. Article excerpts still require a successful page read. With two available publishers, the broker may include a second story from one publisher after considering both; it reports two publishers rather than inflating that count to three. Duplicate URLs/tracking parameters are deduplicated. Multiple articles can cover the same event; semantic story diversity remains a limitation.

This path can still provide a sourced UK briefing when SearXNG is stopped or its upstream engines fail. A topic search that needs SearXNG must instead admit failure. The maintained stopped-search probe therefore uses an explicit documentation-topic search, not a broad briefing that can legitimately use feeds. The prior actual stopped-search result is retained; this candidate's changed stopped-search path has not been re-proven on Docker.

## Real evidence

- The two official feeds were reachable from Zima in a read-only probe: BBC returned 29 entries and Guardian 40 in 0.102 seconds. A later combined discovery/ranking check using the installed bounded page reader took 1.157 seconds, returned three references from two publishers, and extracted two readable article excerpts. This is not combined candidate-image or end-to-end reply latency.
- Four real native-selection requests chose read_page, answer_directly, web_search and read_page respectively. Subsequent answers/tools were controlled fixtures in this selection-only test. Warm selection samples were 3.578 seconds for direct chat and 7.297 seconds for the repeated read; the first read selection took 24.547 seconds. These numbers do not include a real final answer.
- A full local Gemma replay used actually retrieved publisher evidence and selected the native headline scope. It took 24.797 seconds to first content and 62.469 seconds total, excluding a fresh retrieval. The answer merged three references into two events rather than providing the requested three separate items. Its wage and royal-tour summary aligns with the captured excerpts; this is alignment, not independent reporting verification or comprehensive coverage.
- A full supplied-page request actually read the official SearXNG documentation through the installed broker (0.734 seconds for the tool) and correctly explained format=json and instance-format restrictions. First content was 8.312 seconds; completion 27.890 seconds.
- Real banter selected answer_directly, made no external call and produced a relevant comeback rather than a promise or AI/hands explanation. First content was 7.235 seconds and completion 8.469 seconds. This is slower than the earlier approximately 3.3-second accepted text starts. No speed improvement is claimed or silently accepted.

All 106 software checks passed in 7.854 seconds. They cover action validation/retry, untrusted-result restrictions, public-address guards, feeds, exact-text/date retention, image checksum mismatch and prior image rollback. Fixtures do not replace actual image checks, source/claim review or real Discord/voice delivery tests. No Discord test messages were sent. Shared model inference capacity was used for the diagnostic generations; no model/service configuration changed.

## Next test without promotion

```sh
sudo python3 /media/SSD-SanDisk/GrevMind/code/rework/tools/update_research_sources.py --apply --verify-only
```

The command backs up, builds separately tagged candidates, verifies image file hashes and policy version, tests actual services with temporary histories and saves private reports. It removes its candidate service afterwards and leaves production images unchanged. Enter the sudo password only in the owner's Zima terminal; setup SSH still cannot authenticate sudo. Review actual coverage, facts and latency before approving a switch. General SearXNG searches can still fail under upstream limits; retries are not a cure for those limits.

Primary references: [BBC feed catalogue](https://support.bbc.co.uk/platform/feeds/NewsFeeds.htm), [Guardian feed documentation](https://www.theguardian.com/help/feeds), [llama.cpp b11905 server](https://github.com/ggml-org/llama.cpp/blob/b11905/tools/server/README.md).
