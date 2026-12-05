# UK-news relevance correction

Status: the owner ran this candidate with --verify-only. It failed safely without promotion; news search returned engine errors/rate limits and the page request produced only a promise. See [the subsequent reliability correction](research-reliability.md). The earlier design and evidence below are retained. No coder work, model downloads, training or voice work is included here.

## Failure being fixed

The installed report research-sources-20261027T234935Z.json returned Australian politics, a restricted international article and a newspaper roundup. Three publishers and one dated readable excerpt satisfied the old structural gate even though the answer could not provide a useful UK briefing. The model admitted the shortfall. The gate should not have treated retrieval mechanics as news quality.

## Small changes to the existing path

- Gemma's native web_search chooses region=GB for British/UK news, region=any for other news and general research. No keywords/regexes in user questions select that option.
- For news, the broker adds a calendar-date retrieval hint and uses section-focused fallback domains. Page dates still enforce the requested rolling window; a date in a query/URL is not proof of publication time.
- UK requests exclude explicitly foreign sections such as Guardian Australia/US. Identifiable UK sections rank ahead of unknown sections; read-page metadata can refine that decision. A .co.uk publisher alone never establishes UK relevance. Other-region/global requests retain those sources. Unknown article geography remains unknown, so this narrow deterministic section policy is not semantic verification and can omit relevant cross-border reports.
- News links display actual bulletin dates where available, and distinguish search-only date information. The synthesis instruction warns against carrying yesterday's forecast, warning or scheduled event forward as active today. These instructions do not guarantee perfect compliance.
- The UK structural check requires native region=GB, two publishers/two readable excerpts, a recent page-confirmed date, a readable UK-section article and no explicitly foreign-section sources. The old Australian fixture is rejected. Human relevance and claim/date review remain mandatory.
- The updater has --verify-only: it builds/runs isolated candidates and saves reports, then exits without promoting them. It still backs up first and removes only its candidate container. The next owner command uses this option.

## Actual evidence and limits

Read-only comparisons through existing self-hosted search found useful dated UK-section queries where the broad query favoured indexes and Australian politics. The already installed bounded reader successfully extracted Guardian's UK RAF Fairford article and BBC's storm report, with page-declared dates. This required no search engine, deployment or model change.

A full candidate ranking retry initially returned zero sources with parsing/HTTP errors, rate limits and CAPTCHA. It correctly failed rather than falling back to unfiltered material. After backoff, a single retry took 2.439 seconds and returned Guardian UK politics, BBC's newspaper roundup and Sky finance. Two excerpts were readable and all three had dates, although Sky's was search metadata only. Two URL/section classifications remained unknown. The retrieved texts and dates still need semantic review; the BBC remains a roundup and the Guardian is a previous live blog. This lab used candidate ranking with the installed page reader rather than the candidate Docker image. It is not end-to-end response latency.

One real local Gemma replay used two actually retrieved UK articles, unchanged production context/output limits and an isolated synthetic person/history. It selected purpose=news, region=GB and time_range=day and answered with two relevant source-linked items rather than inventing a third. Completion took 89.156 seconds, first content 27.625 seconds. It described the earlier weather warning as current without resolving its validity at the date boundary. Subsequent source-link date labels and the stronger date instruction are software-checked; that final wording has not been re-proven by another model run. No speed improvement or final fact quality is claimed.

All 98 software checks pass in 7.798 seconds. Actual combined candidate-image checks and final semantic acceptance are pending. No test messages have been posted to Discord. The installed model/core were not changed by these development probes; one local diagnostic generation did share model capacity.

## Next test, without promotion

```sh
sudo python3 /media/SSD-SanDisk/GrevMind/code/rework/tools/update_research_sources.py --apply --verify-only
```

The setup SSH session cannot authenticate sudo. The owner runs the command in their Zima terminal. It reuses existing cached dependencies/weights, saves private evidence under core/acceptance, and leaves production services on their installed images. A failed search or relevance check is a failed candidate check. Review the saved replies before deciding on a live switch. Structural checks do not establish that every claim is relevant or current. Coder work stays on hold.
