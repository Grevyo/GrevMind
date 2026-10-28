# Reviewed research images awaiting owner approval

The owner completed --apply --verify-only on 28 October. Backup grevmind-20261028T082917.084897Z.tar.gz passed integrity checks with two users/twelve chats. All twelve core runtime source files and eight research source/policy files matched the staged manifest; broker policy 3 was confirmed. The temporary candidate was removed without promotion. Production core health remains OK.

Report: core/acceptance/research-sources-20261028T083211Z.json. Its reviewed SHA256 is 49e966b98be144abde94b8725f38e35cf53f0b75b3ceba3b9931b5bf7c77b550.

## Actual results

| Check | First content | Completion | Review |
|---|---:|---:|---|
| UK headlines | 8.292 s | 53.839 s | Three items, two publishers/two excerpts, third source clearly snippet-only |
| General documentation search | 9.461 s | 53.489 s | Actual SearXNG query; answer aligns with primary project documentation |
| Supplied official page | 8.446 s | 30.407 s | Actual read_page, correct JSON-format and instance-setting explanation |
| Banter | 7.092 s | 8.707 s | No external research, but the unwanted AI/no-hands line remains |
| Controlled no-evidence | 8.245 s | 14.813 s | Admitted it could not retrieve evidence; no invented current facts |

The news figures and planned/expected wording are present in the saved BBC/Guardian excerpts. The third item's travel details are in the actual feed summary; its short quotation is supported by the supplied headline. This is source alignment, not independent verification of reporting or comprehensive news coverage. A previous-day bulletin date is visibly labelled. Upstream search can still be rate-limited and live Discord/voice delivery remains untested by these isolated requests.

The evidence supports a functional research update, not completed personality or speed work. Ordinary chat starts are slower than the earlier approximately 3.3-second samples. The owner must decide whether to make that tradeoff live. Coder work stays on hold.

## Promote the already tested images

The recorded immutable image IDs are:

- Core: sha256:9b4fd4026d74f4319c70f1eebfcd19790b0b49e249a4aa77ed818645bb1a9022
- Research: sha256:f229ceabdd530bdabcca99b187e94ac21d315e8d745cc3893350546f906f2a02

The promotion receipt binds those IDs to the reviewed report hash, pre-test runtime/environment snapshot and exact runtime/config file hashes. It is stored at workspaces/research-promotion-20261028T083211Z.json. The newly staged deployment helper changes no runtime application code from tested revision 74d0dcf40a4dc27fc24012f8295094d652760cc2.

Only after owner approval, run:

```sh
sudo python3 /media/SSD-SanDisk/GrevMind/code/rework/tools/promote_research.py --apply 20261028T083211Z
```

It rejects a changed report, runtime/config file, private environment or intervening deployment. It backs up, checks the two immutable images without network/host mounts, and promotes only core/research. It rebuilds nothing and repeats no model generation. A failed start or deployed core-to-broker policy check restores the previous images. Model, search, Discord and voice containers are not restarted, but core/research briefly restart and in-flight requests may be interrupted. Old image IDs and rollback records remain.

The helper has 110 passing software checks in 8.513 seconds, including report/source binding, runtime-edit rejection, immutable-ID validation and post-promotion connection-failure rollback. Actual Docker promotion has not been performed. The setup SSH session still lacks sudo authentication, so the owner runs the command and enters the password only in their terminal. No model-generated code is executed; the isolated image checks run only the maintained source verifier.
