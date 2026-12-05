# Research source-policy update

Status: version 1 installed on 27 October at revision 86ae26dede814ce38b85913cbf88880ab4b87956, but source quality was not accepted. Its checks passed mechanically while counting an Australian live blog toward UK-news evidence. See [the relevance correction](research-source-relevance.md) for the next staged, test-only check. Coder work remains on hold at the owner's request. The sections below retain version 1's design and pre-installation evidence.

## What changes

Gemma chooses a typed native search purpose: news for reported current events; general for documentation and other research. This is not keyword routing of user questions. Explicit /search still forces a native lookup. Ordinary banter needs no tool. General research and direct official-page reading are preserved.

News first tries SearXNG's news category with the requested time window (normally the last day). On the actual installation, those engines returned no results and reported parser/HTTP/rate errors. If fewer than three publishers are eligible, the broker tries general search with a fixed newsroom-domain scope, then enforces its own publisher/article-path filter. SearXNG site filters alone are not trusted. Search modifiers that could select other engines/categories or redirect away from JSON are rejected; the trusted search-JSON client also refuses redirects and proxies.

Versioned research/publishers.json groups BBC's domains as one publisher and includes Reuters, AP, Guardian, Sky, ITV, FT, Independent and Telegraph. News results exclude social posts, commercial roundups, front-page indexes, TV/programme indexes and unrelated official notices. This deliberately narrow initial set can miss valuable regional and specialist reporting; inclusion is not a truth certificate. General research can still use other domains, including official project documentation. Official statements and opinion should be attributed as such, rather than treated as independent confirmation.

Candidates are deduplicated before reading, with at most one result per publisher. At most three sources are returned, with a goal of two readable excerpts. Page metadata records declared publication/update dates and article type, with unknown dates left unknown. Date-bearing URL paths and the query date do not establish publication time. Clearly stale/future news is discarded. The extractor refuses bodies whose metadata explicitly declares restricted access; unavailable pages remain labelled snippet-only. Redirects cannot silently replace a newsroom article with unrelated commercial or official content.

Text replies append the actual retrieved links and deterministic coverage: publishers, readable excerpts, unconfirmed dates, and a one-publisher warning when applicable. Each news link has its own excerpt/snippet and date-status label, regardless of the model's wording. Page text is capped at 2,500 characters: an excerpt is not a complete article. A BBC newspaper roundup remains a roundup; three publishers do not independently corroborate every claim. The synthesis instruction requires those distinctions. Semantic claim/source alignment still needs human review.

Budgets: one native research round, at most two searches, eight seconds per search, shared twelve-second page budget, 28-second total tool deadline. Existing public-IP pinning, redirect validation, parser limits, rate/concurrency limits and private service authentication remain.

## Evidence before deployment

Read-only comparisons used the already running SearXNG and page broker. One baseline returned Facebook, Sky and a front-page index. The candidate returned BBC, ITV and Sky, with two readable excerpts and a BBC page-metadata date inside the requested day. Two source dates remained unknown and Sky was snippet-only. This lab fetched metadata separately using the bounded public fetcher; it is not proof of the final container's combined extraction path or latency. Actual candidate-container checks are still required.

Two local Gemma tests selected native purpose=news/time_range=day and admitted the controlled no-source failure. Banter did not call a tool. Two natural documentation requests only promised to search without doing so; that remains a model reliability limitation. Explicit /search and direct supplied-page requests are checked separately. We do not count a promise as retrieval.

The software suite covers source boundaries, duplicate publishers, stale/future/unknown dates, metadata, restricted access, filtered fallback, redirects, no-eligible failures, displayed coverage and restoring both live images after a failed promotion. Fixtures do not establish model quality or Docker readiness.

Final candidate suite: 92 tests passed in 7.796 seconds. Candidate Compose YAML parses and has a unique service name, no host port and no host-data mount. Docker's actual merged configuration is checked by the updater before building.

A replay of the captured real BBC/ITV/Sky evidence through local Gemma completed within the unchanged production context/output budget. The revised answer preserved secondary newspaper attribution; first content took 8.266 seconds and completion 55.234 seconds. This replay did not execute a fresh search and is not a speed improvement. The prose still failed to state ITV's unconfirmed date explicitly, so a later deterministic footer change labels the date/evidence status beside each source link; fixtures verify those labels. Neither the replay nor unit checks prove the final combined extraction container. No Discord messages or production histories were used.

## Apply the isolated candidate gate

```sh
sudo python3 /media/SSD-SanDisk/GrevMind/code/rework/tools/update_research_sources.py --apply
```

This updater requires the existing research-enabled installation. It backs up first and records the current core/research image IDs. It builds separately tagged candidates and starts only a uniquely named research-candidate service, with no published port or host-data mount. Production DNS continues to use the old research service.

An ephemeral core uses synthetic people and temporary histories with the candidate broker, unchanged production generation/context settings, and the actual local Gemma. It posts no Discord messages. Real checks require two news publishers, a readable excerpt, a page-confirmed recent date and visible coverage; general search and official documentation reading must work. A controlled no-eligible-sources case verifies the native failure path, whose wording still needs review. Reports retain evidence privately under core/acceptance/research-sources-*.json; console output omits article excerpts.

Only after these checks pass are the candidate image IDs promoted and the core/research containers recreated. A health failure restores both previous image IDs and recreates those two services. Candidate failure leaves current services running. No .env flag is changed, model weights downloaded, or model/search/Discord/voice container restarted. Research requests may briefly fail during the two-service switch. No automatic destructive cleanup or project-wide down/prune is used. The source stager retains the earlier source tree as well as the image rollback record.

The owner runs this one sudo command because the setup SSH session has no sudo authentication. That restriction is not bypassed. After applying, review actual replies and coverage before accepting source quality or proceeding to coder planning.

References: [SearXNG search API](https://docs.searxng.org/dev/search_api.html), [SearXNG search syntax](https://docs.searxng.org/user/search-syntax.html).

## Installed result and failed quality review

Backup grevmind-20261027T234721.260794Z.tar.gz passed integrity checks with two users/twelve chats. The candidate tests completed and version 1 promoted only core/research, then removed its own candidate container. Saved report: core/acceptance/research-sources-20261027T234935Z.json. The news answer honestly admitted it lacked three useful UK stories. Nevertheless, the gate counted a newly updated Australian politics page as readable dated evidence because it checked publisher/date/diversity, not requested geography. This is a quality failure, not successful news acceptance. Documentation/search/page-reading and the controlled no-evidence response worked. Core health subsequently responded OK.
