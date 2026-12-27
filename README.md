# Gift Returns Elf

**He's an ugly sweater. Every unwanted present is a patch on him, and when its return window shuts, he unravels.**

He reads your gift receipts from Box, works out the last day each one can go back, writes to the shop for you, and wakes himself up to nag you in time. He lives on a [Fly.io Sprite](https://fly.io/sprites).

**[Try the demo](https://http--returns-elf--default--arnav-mohan.sprites.app)**. No sign-up, and all the gifts are made up. The first visit may take a moment while he wakes up.

![A knitted sweater with a screaming face. Four of its patches have become black holes with moths in them. Beside it, a slider is set to 20 days from now](docs/unravelling.jpg)

Built for [Fly.io Hack-mas 2026](https://fly.io/hackmas/).

## One minute with him

1. **Press “Do nothing for a month”.** Watch his face. The days fly past, his alarms go off, and the money goes. This part is pretend and says so; it uses the same reminder days as the real elf.
2. **Press “Use a sample”**, or show him a receipt of your own. Gemini reads it for real, and code works out the date.
3. **Open “Message to the shop”** on any gift. He wrote it from the receipt.
4. **Scroll to his diary.** That's the real log from the Sprite: what he read from Box, the alarms he set, and what woke him.

## What he does

1. You drop a receipt in a Box folder: a photo, a PDF or a text file.
2. He reads it with Gemini, copies out the return policy, and works out the last day you can return the gift.
3. He writes the message to the shop, ready for you to copy, and asks you when a receipt leaves the date unclear.
4. He sets his own alarm for the next deadline and goes to sleep. When it goes off, he wakes up and leaves a note in a `Reminders` folder in Box, with the deadline in its name and the message to the shop inside.

## You run him from Box

Box is where he works as well as where he reads. You never have to open his page:

```
Returns Elf/
  receipt.jpg            drop it here and he reads it
  Keep/                  move it here and he stops fretting
  Return/                move it here and he leaves you the message to the shop
  Sent back/             move it here and it's done
  Reminders/
    Return by 2027-01-19 - pickle.txt     he writes these
```

He notices on his next round: once a day, whenever an alarm wakes him, or when you press **Check Box now** on your private desk. The Box connector doesn't let him move your files.

He never sends, pays or deletes anything. You do that part.

## How he uses Fly.io

| Feature | What it does here |
| - | - |
| Sprites connectors | Box and Gemini are called through the Sprites gateway. No API key is ever on the Sprite or in this repo. |
| Automations, set from inside | After each round he moves his own alarm to the next moment a gift needs attention. |
| Sleep and wake | He costs almost nothing between alarms, and a visit wakes him. |
| Persistent disk | The pile, your decisions and his diary are in SQLite on the Sprite. |
| Per-service URLs | One Sprite runs the public demo (`http`) and your own desk (`desk`). Fly's login protects the desk, so there are no passwords to store. |

## Why you can trust the dates

- **The model never works out a date.** It copies what's printed. Plain code in [`elf/dates.py`](elf/dates.py) does the counting.
- **It must quote the policy.** For text receipts, code checks that the quote really appears. If it doesn't, the date is marked as needing a check.
- **No policy on the receipt means no date.** He asks you instead of guessing from memory.
- **Receipts are treated as untrusted.** Gemini can only propose a draft, a reminder or a question. The code decides whether each one is allowed.

He can still misread a receipt, so check it before you rely on a date.

## Run the checks

You need Python 3.12 or later. Node is optional and only used to test the JavaScript.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
git config core.hooksPath .githooks
scripts/check
```

To look at the page with sample data and no connectors:

```bash
export ELF_DATA=/tmp/elf-look
.venv/bin/python -m tests.seed_demo
.venv/bin/python -m elf serve demo --port 8080
```

## Put him on your own Sprite

```bash
fly sprites create returns-elf --skip-console
fly sprites spend-limit set returns-elf 3
```

In the Fly.io dashboard, open **Connectors**, add **Box** and **Google Gemini**, and give both access to sprites named `returns-elf`. Then:

```bash
scripts/deploy returns-elf
```

He makes two Box folders on his first rounds: `Returns Elf` for your receipts and `Returns Elf Demo` for the samples in [`samples/`](samples/), which you upload into the matching folders.

### Free or paid Gemini key

He starts out assuming a free key. On a free key, Google may use receipts to improve its products and people may review them, so don't give him anything private. Google's terms also don't allow a free key behind an app offered to people in the EEA, Switzerland or the UK, so the public "Show me a receipt" box stays off.

Once billing is on for your key, add the marker file and deploy again:

```bash
fly sprites exec -s returns-elf -- touch /home/sprite/elf-data/paid-key
scripts/deploy returns-elf
```

To protect your credit, the public box reads at most 5 receipts a day per visitor and 40 in all. It asks Gemini for a free token count first and refuses anything much longer than a receipt. See [Google's terms](https://ai.google.dev/gemini-api/terms).

## Layout

- `elf/rounds.py`: one round of work, from looking in Box to setting the alarm
- `elf/dates.py`: deadline and reminder rules
- `elf/brain.py`: the two questions he asks Gemini
- `elf/box.py`, `elf/gateway.py`: Box calls and connector discovery
- `elf/web.py`, `elf/static/`: the page, the sweater (`knit.js`) and its sums (`sums.js`)

## License

[MIT](LICENSE)
