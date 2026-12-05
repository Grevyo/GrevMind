# Account-aware group participation

Code revision 9bd34a5ce0995e1c08b892a6d3b1933d0cefa2ba is installed. No test messages were posted to Discord by the installer or model reviews.

## When it may join in

Direct bot mentions and replies still take priority. Meaningful unaddressed text statements, activities, banter and peer replies can now be considered by the main model. The old question-only gate no longer applies to text. The model chooses a useful contribution or the existing [SILENCE] control. A 20-second interval limits optional considerations; explicit contact bypasses that interval. Brief acknowledgements and empty/one-word chatter do not automatically invoke the model. A considered input is not a promise to respond.

Queued optional replies are discarded when a newer user turn has arrived, including a final check before first content. Once a response is visible it can finish naturally. The more eager gate is text-only; the existing conservative voice gate remains for later voice acceptance.

## Identity and references

The adapter supplies author ID, current username, current display name, mentioned accounts, and reply-message/reply-author IDs. Raw <@ID> references are retained. It fetches an unresolved reply only within the permitted channel; unavailable targets remain unknown rather than guessed. Display names and usernames are labels, never the identity key.

Each stored user turn has its own authenticated identity header. The staged personality update renders it as a compact sentence with quoted labels, rather than a JSON transcript header that the model sometimes copied. Account IDs survive later label changes; two people sharing a nickname remain distinct. Existing public rows preserve the already recorded author ID on migration. The same header carries medium and engagement, so optional/direct turns share a stable system prefix instead of replacing it at the start of the prompt. Older-history summaries are instructed to preserve IDs and aliases.

Mentioning somebody does not make them the author. Replying to somebody does not make their nickname the current speaker. Labels are JSON-quoted data; a newline in a name cannot become a new application-authored message header. Web callers cannot supply authenticated Discord identity metadata or receive these public preferences.

## Account-specific public tone

The owner-requested cutting preference is saved outside Git in /media/SSD-SanDisk/GrevMind/config/discord-people.json, keyed by the verified account ID. Core mounts that file read-only. The example template contains no real account IDs. Aliases help normal conversation; copying an alias does not inherit a preference. The public tone applies only to its specified author, explicitly mentioned target or reply target, with genuine questions still answered usefully. This configuration is separate from the private WebUI owner profile.

## Verification and deployment

52 fixture tests passed in 7.289 seconds. They cover renamed usernames/nicknames, copied labels, mention/reply identity, the target of an earlier bot answer, old-schema migration, duplicate identity rejection, quoted labels, private-web separation, stale replies, cooldown and unchanged voice gating. They do not prove the model's conversational judgement or tone.

The installer can run seven real-model synthetic reviews after installation with --check-group: the original four (joining activity, changed nickname, a different account copying the nickname, and private coordination), plus flatpack banter, a quiz and a settled booking. The original missed opportunity is retained. These use isolated temporary state and synthetic accounts. Reports are saved under core/acceptance; no production transcript is imported and no Discord message is posted. A report is for human review, not a passed three-person live test. Completion checks do not treat an unwanted comment as a semantic pass.

```sh
sudo sh /media/SSD-SanDisk/GrevMind/code/rework/install.sh --apply --discord --check-group
```

The standard backup occurs before public-store schema migration or service changes. This builds the updated text adapter and core and adds the read-only preferences mount. The existing voice gateway already supplies account IDs and remains compatible; its additional username label will be built on the next --voice apply. Voice testing is deferred. No new model is downloaded. Live channel testing remains required.

## Actual installation and model review

The owner ran the command on 27 October. Backup grevmind-20261027T132205.882592Z.tar.gz reported restore_integrity=ok, two users and twelve chats. The model remained running, core and text images rebuilt, and the new text gateway connected.

The installed-model fixture review missed the intended banter contribution: join_activity returned silence. George's renamed-account example returned a mild comeback, the copied-nickname example received a useful factual answer, and the personal coordination example correctly stayed silent. These are real model outputs over synthetic accounts, not a passed live three-person group test. Account tracking mechanics pass tests; the model's willingness and requested tone are not accepted as complete.

A follow-up comparison used the existing model through a temporary localhost-only SSH tunnel with temporary state and two requested seeds per scenario. It changed no live settings or production history. The installed wording stayed silent in both activity samples. Revised wording joined once but emitted an invented identity header; its second sample stayed silent. Both left personal coordination alone. The revision was rejected and not deployed. Two samples per case do not establish a population success rate. The tunnel was closed.

Discord's documented user/member/message fields: https://github.com/discord/discord-api-docs/blob/main/developers/resources/user.mdx and https://github.com/discord/discord-api-docs/blob/main/developers/resources/guild.mdx.

## Approved personality candidate and comparison

The owner approved eight fictional group-style exchanges for testing on 27 October. They are in config/group-style-examples.json, separate from the existing ten shared examples. The group examples are supplied only to public Discord requests, explicitly labelled fictional and excluded from stored conversation and history summaries. No model weights, sampling settings or private WebUI profile were changed. This is prompt-based personality work, not a trained fine-tune.

A JSON-header candidate with the examples leaked invented participant headers and was rejected. The selected compact-label candidate completed twenty initial/holdout replies without that leakage. It joined five of six sampled activity opportunities and left all four private coordination samples alone. Two settled-booking samples still produced unnecessary remarks; one also made an unsupported late-arrival dig. These small samples are qualitative evidence, not a population success rate or live-channel acceptance.

On unseen music banter after a rename, one reply was: "If having taste means whatever it is you're listening to, I'll happily stay uncultured." Genuine questions still received useful explanations. Eight final requests through the actual revised Core distinguished renamed accounts sharing a label, kept an explicitly mentioned target separate from the speaker, declined to claim stream access, and did not carry the demonstrations' food/quiz/late-arrival facts into memory. Two requested seeds were used for each of those four cases.

Warm first content in the holdout was about 3.3–5.8 seconds, with a cold prefix about 16.4 seconds. The expanded examples have a cost; no speed improvement is claimed. An alternate sampling profile was compared and rejected because it did not clearly improve the conversation. The selected settings remain unchanged.

54 isolated software tests passed in 7.350 seconds. The extra checks verify that group examples stay out of private web prompts and stored public turns, and that the combined example budget is enforced. Real-model reports retain raw replies and timings, including failures. The owner applied the candidate as recorded below. Voice tests remain deferred.

## Personality installation, 27 October

The owner applied revision 9bd34a5ce0995e1c08b892a6d3b1933d0cefa2ba. Backup grevmind-20261027T181154.019054Z.tar.gz reported restore_integrity=ok, two users and twelve chats. The model remained running; core and text images rebuilt and the gateway reconnected. Subsequent core/WebUI health endpoints responded.

The seven installed-model cases joined flatpack banter ("A coaster. Brilliant. Might as well use the manual to level the table while you're at it.") and the geography quiz. The quiz response assumed a pub that the fixture had not established. Ranked-game banter still returned silence. The renamed-account comeback was sharper: "Big talk for someone who's probably one bad spawn away from a meltdown. Show us then." The copied nickname received a useful save-file answer; private coordination and the settled booking were correctly silent in this run.

First content in responding cases was 2.759–5.288 seconds; silent decisions took 4.579–7.755 seconds. The report is core/acceptance/group-probe-20261027T181253Z.json. These are actual installed-model replies with fictional accounts and isolated databases, not a passed live-channel conversation. Earlier unnecessary settled-plan comments remain part of the comparison evidence. No further apply is needed for this revision; real group behaviour is the next review.
