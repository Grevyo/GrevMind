# Connecting StackChan

**Tested so far:** a pretend StackChan and a pretend Xiaozhi cloud on this computer. No real StackChan has been connected.
The steps in the app come from M5Stack's documents and its published app source, so a button may be named slightly differently.

## How it works

StackChan's stock firmware uses Xiaozhi's cloud to listen, talk and chat. Keep that firmware: nothing here needs a different one.
Xiaozhi can also use tools. It gives each StackChan a private address, `wss://api.xiaozhi.me/mcp/?token=…`. GrevMind connects **out** to it, so
nothing at home is opened to the internet.

StackChan gets three tools: `ask_home`, `confirm` and `remember`. It never gets the tablet's own controls, the Control Centre or any key.

## What leaves the house

What you say to StackChan goes to Xiaozhi's cloud anyway. With the line on, GrevMind's spoken answers do too, such as "Eggs: 5 in the fridge" or an
appointment you asked about. The Wi-Fi password and money are always refused. GrevMind can only show what StackChan asked GrevMind. Its other
conversations stay with Xiaozhi.

**The line stays off until you turn it on.**

## Where this is going: all of it at home

Xiaozhi's cloud is only the starting point. The aim is for StackChan's listening, talking and chatting to run on GrevZima too, so nothing said to it
leaves the house. None of that is built or tested. To settle first, once a real one is here:

- whether the stock firmware can be pointed at a server at home, or needs different software (with a tested way back to the original);
- where speech recognition and the voice run: the P2000 is mostly taken by the main model, and the K2200 is slow;
- that GrevMind's own checks still apply, whichever way the words arrive.

Until then, the GrevDots are the ones to use for anything private: they listen and talk on the home network alone.

## When it arrives

1. Charge it. Don't turn the head or base by hand while it's on.
2. Install **StackChan World** on a phone and sign in with an M5Stack account.
3. Turn StackChan on, let it test its motors, then add it in the app. Match the ID to the one on its screen. Use 2.4 GHz Wi-Fi.
4. Check it chats by itself before going on.
5. In the Control Centre: **Devices → Add a device**, kind **StackChan**. Start with **Ask about the house** only.
6. In StackChan World: the StackChan's settings → **MCP** → tap **Access point address** to copy it. Treat it like a password.
7. Back in the Control Centre, on StackChan's card: paste it under **Access address**, then **Turn on**. It should say **Connected**.
8. In the app's AI Agent settings, add this to its personality, then restart StackChan:
   *"For anything about our home (shopping, food, the calendar, chores, reminders), always use ask_home with my exact words, and say its summary. Never say
   something was done unless the status is done. If it needs a confirmation, ask me, and only use confirm after I say yes."*
9. Ask "how many eggs have we got?" The question should appear in **Live**. Then allow **Change things** on its card, and try "add milk to the shopping list".

If it isn't right, **Turn off** on its card stops it at once. Removing the device also deletes the saved address.

## Things to know

- Xiaozhi decides when to use a tool. If it answers a home question by itself, the answer didn't come from GrevMind, and won't be in the history.
- Asked twice in the same words within 30 seconds, a request is done once.
- Removing something from the calendar needs a yes within two minutes.
- Answers are kept under 1,000 bytes, because a similar product's guide gives about 1,024 as the usual limit. M5Stack gives no figure.
- If Xiaozhi or the internet is down, StackChan can't listen or talk. The GrevDots still can, on the home network alone.

## Putting the original firmware back

Use M5Burner (<https://burner.m5stack.com>, in Chrome or Edge, with an M5Stack account): search **StackChan**, tick **Only Official**, connect the USB-C port on
the base, and burn it. If no port shows up, hold **RST** for three seconds until the light turns green. M5Stack documents no way to copy the firmware already
on it, so use the official download.

## Movement and expressions

Every answer has a `mood` (`happy`, `curious` or `sorry`) that StackChan's AI can react to.

A device running your own program (GrevBot, or StackChan with one) can also ask GrevMind for commands: `POST /grevmind/v1/commands/next` with its key and
`{"can": ["expression", "look", "say", "drive", "stop"], "wait": 20}`. It only gets what it said it can do. Driving lasts two seconds at most, `stop` clears
everything waiting, and anything older than 15 seconds is dropped. This has only been tested with a pretend device.
