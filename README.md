# Gift Returns Elf

**He's an ugly sweater. Every unwanted present is a patch on him, and when its return window shuts, he unravels. Then he finds it a new home, and never with whoever gave it to you.**

He reads your gift receipts from Box, works out the last day each one can go back, writes to the shop for you, and wakes himself up to nag you in time. He lives on a [Fly.io Sprite](https://fly.io/sprites).

**[Try the demo](https://http--returns-elf--default--arnav-mohan.sprites.app)**. No sign-up, and all the gifts are made up. The first visit may take a moment while he wakes up.

![A knitted sweater with a screaming face. Four of its patches are now brown paper parcels with pink bows. Beside it, a slider is set to 22 days from now, above a note that Cousin Dave gets the singing fish and Aunt Carol must not know](docs/unravelling.jpg)

Built for [Fly.io Hack-mas 2026](https://fly.io/hackmas/).

## One minute with him

1. **Press “Do nothing for a month”.** Watch his face. The days fly past, his alarms go off, the money goes and the parcels come out. Press “Let me scream” first if you have the sound on. This part is pretend and says so; it uses the same reminder days as the real elf.
2. **Press “Use a sample”**, or show him a receipt of your own. Gemini reads it for real, and code works out the date.
3. **Try to make him slip up.** Say who gave you the present, then try to hand it to them or their friends. The answers come from the same rule the real elf uses.
4. **Open “Message to the shop”** on any gift. He wrote it from the receipt.
5. **Look at “Times I really woke up”.** Nothing there is pretend. It lists each time his alarm or his daily look got him out of bed, what he did, and when he went wrong, with a countdown to the next one. His full diary is at the bottom of the page.

## What he does

1. You drop a receipt in a Box folder: a photo, a PDF or a text file.
2. He reads it with Gemini, copies out the return policy, and works out the last day you can return the gift.
3. He writes the message to the shop, ready for you to copy, and asks you when a receipt leaves the date unclear.
4. He sets his own alarm for the next deadline and goes to sleep. When it goes off, he wakes up and leaves a note in a `Reminders` folder in Box, with the deadline in its name and the message to the shop inside.
5. Once you've sent something back, he waits 10 days. If you haven't told him the money arrived, he writes to the shop again.
6. If a window shuts, he finds the present a new home and leaves you the birthday card a week before the day.

## The one rule of regifting

**A present never goes back to whoever gave it, or to anyone who knows them.**

You keep a list in Box called `People.txt`, with one person on each line:

```
Aunt Carol | May 2 | bingo, singing along | Susan, Grandpa Joe
```

That's their name, birthday, what they like and who they know. The rule is plain code in [`elf/regift.py`](elf/regift.py), not a request to the model: Gemini is only given the names that are allowed, so it can't pick a forbidden one. If the elf doesn't know who gave you something, he asks and won't regift it. Tell him by ending the file name with “from Aunt Carol”; he also reads gift tags.

He only knows about friendships you write down.

## You run him from Box

Box is where he works as well as where he reads. You never have to open his page:

```
Returns Elf/
  receipt.jpg            drop it here and he reads it
  Keep/                  move it here and he stops fretting
  Return/                move it here and he leaves you the message to the shop
  Sent back/             move it here and he watches for the refund
  Refunded/              move it here when the money arrives
  Regift/                move it here and he finds it a home now
  People.txt             who he can regift to
  Reminders/
    Return by 2027-01-19 - pickle.txt               he writes these
    Refund overdue - moose.txt
    Regift to Linda by 2027-01-20 - nose-hair-kit.txt
```

He notices on his next round: once a day, whenever an alarm wakes him, or when you press **Check Box now** on your private desk. The Box connector doesn't let him move your files.

He never sends, pays or deletes anything. You do that part.

## How he uses Fly.io

| Feature | What it does here |
| - | - |
| Sprites connectors | Box and Gemini are called through the Sprites gateway. No API key is ever on the Sprite or in this repo. |
| Automations, set from inside | After each round he moves his own alarm to the next moment something needs doing: a deadline, a late refund or a birthday. |
| Sleep and wake | He costs almost nothing between alarms, and a visit wakes him. |
| Persistent disk | The pile, your decisions and his diary are in SQLite on the Sprite. |
| Per-service URLs | One Sprite runs the public demo (`http`) and your own desk (`desk`). Fly's login protects the desk, so there are no passwords to store. |

### His first real alarm

From his diary on the Sprite, on December 28 (UTC):

```
09:00:02  My alarm went off, so I got up.
09:00:17  I had to stop early. Box answered 500 when asked to list a folder.
17:00:02  Time for my daily look in the Box folder.
17:00:10  Left a reminder in Box: Singing wall fish from Bass & Co Novelties needs to be returned by Jan 4.
```

The alarm worked. Then Box had a hiccup and he gave up. The reminder about the singing fish only went out on his daily look, eight hours later.

That would be no use on the last day of a return window, so now he asks Box again after a few seconds. If a round still fails, he sets his alarm for 10 minutes later, then 30, then two hours.

## Why you can trust the dates

- **The model never works out a date.** It copies what's printed. Plain code in [`elf/dates.py`](elf/dates.py) does the counting.
- **It must quote the policy.** For text receipts, code checks that the quote really appears. If it doesn't, the date is marked as needing a check.
- **No policy on the receipt means no date.** He asks you instead of guessing from memory.
- **Receipts are treated as untrusted.** Gemini can only propose messages, reminders, questions and a name from the allowed list. The code decides whether each one is allowed.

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

The link preview in `elf/static/index.html` names our demo's address. Change it to yours.

## Layout

- `elf/rounds.py`: one round of work, from looking in Box to setting the alarm
- `elf/dates.py`: deadline and reminder rules
- `elf/brain.py`: the two questions he asks Gemini
- `elf/box.py`, `elf/gateway.py`: Box calls and connector discovery
- `elf/regift.py`: who may never be given a present
- `elf/web.py`, `elf/static/`: the page, the sweater (`knit.js`), its sums (`sums.js`), the game (`slip.js`) and the wake-up log (`wakes.js`)

## License

[MIT](LICENSE)
