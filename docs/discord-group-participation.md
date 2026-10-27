# Account-aware group participation

Code revision c783189b47fe89c8caef3823c6d3e84299010212 is installed. No test messages were posted to Discord by the installer or model reviews.

## When it may join in

Direct bot mentions and replies still take priority. Meaningful unaddressed text statements, activities, banter and peer replies can now be considered by the main model. The old question-only gate no longer applies to text. The model chooses a useful contribution or the existing [SILENCE] control. A 20-second interval limits optional considerations; explicit contact bypasses that interval. Brief acknowledgements and empty/one-word chatter do not automatically invoke the model. A considered input is not a promise to respond.

Queued optional replies are discarded when a newer user turn has arrived, including a final check before first content. Once a response is visible it can finish naturally. The more eager gate is text-only; the existing conservative voice gate remains for later voice acceptance.

## Identity and references

The adapter supplies author ID, current username, current display name, mentioned accounts, and reply-message/reply-author IDs. Raw <@ID> references are retained. It fetches an unresolved reply only within the permitted channel; unavailable targets remain unknown rather than guessed. Display names and usernames are labels, never the identity key.

Each stored user turn has its own authenticated identity header. Account IDs survive later label changes; two people sharing a nickname remain distinct. Existing public rows preserve the already recorded author ID on migration. The same header carries medium and engagement, so optional/direct turns share a stable system prefix instead of replacing it at the start of the prompt. Older-history summaries are instructed to preserve IDs and aliases.

Mentioning somebody does not make them the author. Replying to somebody does not make their nickname the current speaker. Labels are JSON-quoted data; a newline in a name cannot become a new application-authored message header. Web callers cannot supply authenticated Discord identity metadata or receive these public preferences.

## Account-specific public tone

The owner-requested cutting preference is saved outside Git in /media/SSD-SanDisk/GrevMind/config/discord-people.json, keyed by the verified account ID. Core mounts that file read-only. The example template contains no real account IDs. Aliases help normal conversation; copying an alias does not inherit a preference. The public tone applies only to its specified author, explicitly mentioned target or reply target, with genuine questions still answered usefully. This configuration is separate from the private WebUI owner profile.

## Verification and deployment

52 fixture tests passed in 7.289 seconds. They cover renamed usernames/nicknames, copied labels, mention/reply identity, the target of an earlier bot answer, old-schema migration, duplicate identity rejection, quoted labels, private-web separation, stale replies, cooldown and unchanged voice gating. They do not prove the model's conversational judgement or tone.

The installer can run four real-model synthetic reviews after installation with --check-group: joining activity, the configured person's changed nickname, a different account copying the nickname, and personal coordination that should be left alone. These use isolated temporary state and synthetic accounts. Reports are saved under core/acceptance; no production transcript is imported and no Discord message is posted. A report is for human review, not a passed three-person live test.

```sh
sudo sh /media/SSD-SanDisk/GrevMind/code/rework/install.sh --apply --discord --check-group
```

The standard backup occurs before public-store schema migration or service changes. This builds the updated text adapter and core and adds the read-only preferences mount. The existing voice gateway already supplies account IDs and remains compatible; its additional username label will be built on the next --voice apply. Voice testing is deferred. No new model is downloaded. Live channel testing remains required.

## Actual installation and model review

The owner ran the command on 27 October. Backup grevmind-20261027T132205.882592Z.tar.gz reported restore_integrity=ok, two users and twelve chats. The model remained running, core and text images rebuilt, and the new text gateway connected.

The installed-model fixture review missed the intended banter contribution: join_activity returned silence. George's renamed-account example returned a mild comeback, the copied-nickname example received a useful factual answer, and the personal coordination example correctly stayed silent. These are real model outputs over synthetic accounts, not a passed live three-person group test. Account tracking mechanics pass tests; the model's willingness and requested tone are not accepted as complete.

A follow-up comparison used the existing model through a temporary localhost-only SSH tunnel with temporary state and two requested seeds per scenario. It changed no live settings or production history. The installed wording stayed silent in both activity samples. Revised wording joined once but emitted an invented identity header; its second sample stayed silent. Both left personal coordination alone. The revision was rejected and not deployed. Two samples per case do not establish a population success rate. The tunnel was closed.

Discord's documented user/member/message fields: https://github.com/discord/discord-api-docs/blob/main/developers/resources/user.mdx and https://github.com/discord/discord-api-docs/blob/main/developers/resources/guild.mdx.
