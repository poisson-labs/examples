# Two Go1 policies on conditions held out from training

Two versions of one walking policy for a simulated Unitree Go1 robot dog, compared on 37 conditions
that neither version practised on, and on 12 ordinary ones. The list of conditions is sealed in
public before either policy is run on any of them, and the result is published whatever it says.

What you get from this folder:

- **One command, `go1 verdict`, that rebuilds the whole result on your own machine.** It costs
  nothing and needs no key, no login and no GPU. It reads the stored measurements of every rollout,
  works out each outcome again by the failure rule, compares the two policies with
  [Prove](https://github.com/poisson-labs/prove), and prints what the records show.
- **Everything the result rests on, in files you can read:** the 49 conditions, the failure rule,
  the seeds, and the rules that decide when the result may be called a gain. All of it is fixed
  before the first new rollout. The two policies are in `policies/`, as plain numbers.

> **There are no results yet.** The list of conditions is sealed, the simulator's wiring has passed
> its six checks and the setup check has passed, but neither policy has been run on any of the 49
> conditions. Until both have, `go1 verdict` prints `Refused: there are no results yet.` This page
> will say so when that changes.

## Run it, for $0

Python 3.11 or later.

```bash
git clone https://github.com/poisson-labs/examples
cd examples/go1-two-policies
python3 -m venv .venv && source .venv/bin/activate
pip install .
go1 verdict
```

`pip install .` brings Prove (`poisson-prove==0.7.5`) and what it needs. It does not install a
simulator, and `go1 verdict` loads none. Run `go1 verdict` from this folder: it reads the records
that lie here. It takes well under a minute.

## What `go1 verdict` prints

First, what was read: how many rollouts, the first characters of the rollout file's hash, and the
commit at which the list of conditions became public.

Then three comparisons of the second policy with the first. Each has a heading with a word from
Prove, one sentence, the method, and a table with one line a condition:

| Part | Asks | What it is for |
|---|---|---|
| Held-out conditions (37) | How often each policy kept walking | **The claim.** The result is called a gain only if Prove's word here is `safer` |
| Plain conditions (12) | The same, on ordinary conditions | It can only stop the claim: nothing ordinary may get significantly worse |
| Falls only (37) | How often each policy fell, on the held-out conditions | The failure rule of the two published sweeps, for comparison. It makes no claim |

**The word** is Prove's, on the whole set:

| Word | Means |
|---|---|
| `safer` | at least one condition counts as better, and none as worse |
| `worse` | at least one counts as worse, and none as better |
| `trade` | some count as better and some as worse |
| `no significant change` | none counts, and on every condition a change of 10 points could have been told |
| `too small to tell` | none counts, and on some condition a change of 10 points could not have been told |

Better means walking more often, or falling less often. A part in which the outcome never happened
under either policy has no word: there is nothing to compare.

**The table.** `first` and `second` are the share of rollouts with that part's outcome (walked, or
fell) under each policy, and `change` is their difference. `counts` says whether the difference on
that condition is significant after correcting for every condition in its set: `more` or `less`
often under the second policy, or `no`. In "Falls only", `less` is the good direction. The last
column is what the comparison could have seen on that condition: the rise and the fall that would
be caught 4 times in 5, or `none` where there is no room for one (no rise where everybody already
walked). A smaller change is caught less often, and a larger one can still be missed.

Then one line on rollouts in which physics broke down, and on how many held-out conditions were
no test at all: those where both policies failed (fell or stalled) every time, or both walked
every time.

Then the last word: `Called a gain: yes.` or `Called a gain: no.` followed by every reason that
holds. It is not called a gain if any of these holds:

1. The word on the held-out conditions is not safer.
2. A plain condition got significantly worse, or the word on the plain conditions is neither no
   significant change nor safer.
3. The word on falls only is worse or trade.
4. Physics broke down in more than 1 in 100 rollouts of a condition.
5. A check has no stored pass, or its plant passed.
6. The setup check failed twice.

With rule 4 there is no verdict at all: the three parts are not printed.

The last line names a Prove store that the command wrote in a temporary folder (under a megabyte;
delete it when you like), and the command that reads the claim in Prove itself. Prove's own table
marks a condition by another rule than the one its word is counted by, so its marks can differ from
the `counts` column here; the word and the figures are the same.

`go1 verdict` exits 0 whatever the verdict is, 4 if what it worked out differs from the verdict
stored in `record/verdict.json`, and 1 if it refuses to read. It refuses, in one line, when the
code here or any file it reads is not the one that was sealed, and when the rollout file is not
whole.

## What was tested

**The two policies.** Both were trained once, in simulation, by the code of
[policy-robustness-sweep](https://github.com/poisson-labs/policy-robustness-sweep). The second was
trained like the first with two things changed in what it practised on:

| What training drew at random | First policy (v0) | Second policy (v1) |
|---|---|---|
| Floor friction | 0.4 to 1.0 | 0.1 to 1.0 |
| Kicks to the body | none | on: at most 0.2 s long, at most 1.162 m/s of momentum in one kick |
| Asked speed forward or back, sideways, turning | up to 1.5 m/s, 0.8 m/s, 1.2 rad/s | the same |

**The 49 conditions.** Each is a floor friction, a push (or none) and an asked motion. A push is a
level force on the robot's body, given as a share of its weight, that starts 2.0 s into a 5 s
rollout and lasts 0.5 s. Its direction is counted from where the robot faces: 0 pushes it forward,
90 to its left.

- **37 held out.** Held out from training means: the condition lies outside everything either
  training run could have drawn, by the training code's own limits, either on floor friction or by
  a push that is both longer and carries more momentum than any one kick; and neither policy had
  been run on it when the list was published. They are hard shoves from seven sides on an ordinary
  floor (21), slippery floors (8) and grippy floors (8).
- **12 plain.** Friction 0.45, 0.7 and 0.95 with no push, each walking forward, backward, sideways
  and turning. All lie inside both training runs' ranges.

Each condition is run 1,000 times under each policy, on the same 1,000 seeds: 98,000 rollouts.
[`src/go1_two_policies/settled.py`](src/go1_two_policies/settled.py) holds every one of these
numbers, and `conditions.json`, once it is written, is the sealed list.

**What this does not claim:**

- Not that the conditions are unlike training in every way. A push and a kick are both forces on
  the same body, and the second policy was kicked from every side. Each push here is longer than
  any one kick in training and carries more momentum; a kick could peak higher.
- Not that the training recipe causes the difference. Each recipe was trained once, so this
  compares two policies. Another training run of the same recipe might differ.
- Not that the second policy was designed blind. Its changes were chosen after seeing the first
  fall on slippery floors and under pushes.

## The failure rule

[`src/go1_two_policies/rule.py`](src/go1_two_policies/rule.py) turns one rollout into one outcome.
A rollout is 250 steps of 0.02 s.

- **fell**: at any step the body was lower than 0.15 m, or rolled or pitched past 60 degrees.
- **walked**: it did not fall, and in the last second every foot left the floor for at least three
  steps and landed again, and the robot covered at least half the distance it was asked to, along
  the way it was asked to go, fixed by where it faced at the first step. Asked to turn, it turned
  at least half as far as asked, the right way round, and drifted no more than 0.2 m.
- **stalled**: anything else. A robot that stands still, slides, or walks off its own way has not
  fallen and has not walked.
- A rollout in which the simulator's numbers stopped being finite before any fall has **no
  outcome**. It is counted as a breakdown, and left out of its condition's shares.

Every measurement is rounded to six decimals before it is compared with a limit or stored, so the
stored numbers give the same outcomes on any machine.

## How the comparison is made

Both policies run each condition on the same seeds, so every rollout of one has a twin in the
other that started from the same state. Prove compares the twins with McNemar's exact test on each
condition, and a condition counts only if its difference survives the correction across its own
set, at 0.05. The held-out set and the plain set are corrected separately, and nothing is
corrected across all 49. With 1,000 seeds a change of 10 points on one condition is caught at
least 4 times in 5.

`go1 verdict` asks Prove as you would, through its own command (`poisson-prove diff`), and reads
which conditions count from Prove's answer. It does no statistics of its own.

## What is sealed, and when

`conditions.json` names the 49 conditions, the seeds, the rule's constants, the two policies by
their hashes, the code by its hash, and the six sentences above. It is committed to the public
`main` branch before the first rollout on any of the 49, and never changes afterwards. No code
file changes after it either: a fault found later is told on this page and not mended in place,
because mended code is not the code that was sealed.

Before that there are three small runs on Modal, called starts:

| Start | What it does |
|---|---|
| 1 | Checks the wiring: that the two policies are the recorded ones and act as their files say, that twins start from the same state, that the asked motion, the push and the floor's friction are what was asked for, and that the rule sees walking. Each check is also fed a planted fault that it must catch. None of its rows is one of the 49 |
| 2 | The setup check: on 12 published conditions, today's simulator must give back what was published, and the first policy compared with itself must read as no significant change |
| 3 | The 49 conditions |

## Run it on your own Modal account

You can run the three starts again yourself, on a rented GPU, and compare what you get with what is
published here. **This opens once our own results are public.** Until then `go1 start 1 --record mine`
prints `Refused: a run of your own is for after the published one, and there are no published results
yet.`

It costs money: about $2 is expected for all three, at Modal's price of December 2026. Nothing here
counts or caps what you spend. Modal's own time limits do: they hold the three starts to $4.39, with
one restart of each by Modal, and the building of the image to $0.09 more.

```bash
pip install -e '.[start]'
modal token new
go1 start 1 --record mine
go1 start 2 --record mine
go1 start 3 --record mine
go1 verdict --record mine
```

- **Run them in this order, from a clean clone of `main`.** Each start is refused if the one before
  it has not passed, or if a file that was sealed is not the sealed one here.
- **Stay with it, and keep the computer awake** (`caffeinate -is go1 start 1 …` on a Mac). A start
  lives as long as the command. Each prints how long Modal lets it work: 600, 800 and 1,700 seconds.
- **`mine` is any folder name** of letters, digits and hyphens. Your results go there, beside
  `record/`, and nothing in `record/` is touched.
- **One at a time.** `go1 start`, `image`, `seal` and `usage` hold one lock for your user on this
  computer, in whichever clone they run. A second one is refused at once and waits for nothing.
- **`mine/` has to be writable, and a folder of its own.** A start whose result could not be kept is
  refused before it begins, and so is a name that is a link.
- **A start that ends without its result keeps nothing** and says why. Run the same command again.
  Press Ctrl-C to give one up, then see that `modal app list` shows its app as stopped. Ctrl-C after
  the last file is in place changes nothing: the start says that it is complete.
- **A start is refused while Modal's client is set to build images again,** by `MODAL_FORCE_BUILD`,
  `MODAL_IGNORE_CACHE`, `MODAL_IMAGE_BUILDER_VERSION`, `MODAL_FUNCTION_RUNTIME` or the same in
  `.modal.toml`. Such a build is paid for and nothing here would have counted it.
- **The first start also builds the container's image,** from `requirements-gpu.lock`: every package
  by version and hash.
- `go1 verdict --record mine` reads your results by the same rules, and ends with a comparison of its
  words with ours. The counts can differ by a little; the words should not.

### How our own run is held to $5

Ours is run by the same command without `--record`, and every guard on it is in this folder:

- **A start sets aside the most that Modal's limits let it cost,** with one restart, before it
  begins: $1.0910, $1.2629 and $2.0360, and $0.0900 for building the image. Every one of them once is
  $4.4799. The sum is kept in `record/ledger.jsonl`, one line at a time, and a start that would take
  it past $5.0000 is refused. A line is read as a set-aside only with the amount and the times that
  its start has.
- **One command at a time.** `go1 image`, `start`, `seal` and `usage` take one lock before their
  first question and hold it to their last word. It lies in the home folder
  (`~/.go1-two-policies/lock`), so a second clone meets the same one. A command that finds it taken
  is refused at once, and a command that is killed frees it.
- **Each file is read once.** What a command checked is what it writes in the ledger, and after the
  seal the container is told the sealed hashes themselves and compares its own files with them.
- **What is public has happened.** A start 3 whose result is on the public `main` is not run again,
  whatever a folder holds, and a repeat of the setup check counts only with the failed first one
  beside it. Where the setup check stands is read in one way by every command that asks. A record of
  it counts only as the attempt its name says, of this sealed list, with its own rollout file, and
  one that is both here and public is the same in both places. A public file that git cannot read
  from the clone is a refusal, never a file that is not there.
- **Nothing is started while an app of this example is up.** `go1 image` and `go1 start` ask Modal
  for its list of apps and are refused while one is not stopped, as `go1 usage` is. Right after a
  command ends, Modal can show its app as stopping for a few seconds: wait until `modal app list`
  shows it as stopped, and run the command again.
- **An image counts as built from the two files its line names.** `requirements-gpu.lock` and the
  image file are read again after the build, and if either changed no line says an image was built.
- **Each start is started once.** A second try has to be allowed by a person, who gives the figure
  Modal shows and the reason: `go1 usage <dollars> "<what happened, and what changed>" --again <n>`.
  Both stay in the ledger.
- **Modal's figure takes the place of the set-asides before it,** since a start costs less than the most
  it could. So where a start or the seal is refused for the cap, `go1 usage <dollars> "<why>"` with the
  figure Modal shows may make the room. It is taken only once every app of this example has stopped,
  and a figure in the ledger is never below the one before it.
- **A container's first act is to leave a marker.** One that Modal starts again finds it and stops.
- **A result is kept whole or not at all.** Every batch is checked before anything is written into
  `record/`, and start 1's record is held to its two batches, its count of 200, times above zero, the
  GPU that was asked for and the settled file. The folder a result is made ready in is there before
  the start's line is written.
- **What this does not hold:** a second restart of one start by Modal, before its marker is written.
  Each costs up to $0.32. A person watches for it, and Modal's own page shows it.
- **Nor two computers at the same moment.** The lock is one computer's. A second computer is refused
  once the first one's app is in Modal's list, and not in the moment before that. Our run is made
  from one computer.

`go1 seal` writes `conditions.json` once start 1 has passed and everything that starts 2 and 3 will
ask for is in place. It counts from the moment it is on the public `main` branch.

### What the simulator does by itself

- **The first action of every rollout is chosen on a random asked motion.** The environment draws
  one when it resets, before the asked motion can be set; from the second step on the policy sees
  the asked one. It is the same for both policies, and the two published sweeps ran the same way.
- **A robot that has tipped right over is asked for a new motion** by the environment. By then it
  has already fallen by the rule.

## The state of the example

| | |
|---|---|
| The reader (`go1 verdict`), the rule, the conditions | here |
| The launcher (`go1 image`, `go1 start`, `go1 seal`, `go1 usage`) and the simulator's side | here. The image is built, start 1 has passed its six checks and start 2, the setup check, has passed. Start 3 has not been run |
| The container's package list, `requirements-gpu.lock`, and the robot model's, `robot-model.json` | here |
| The two policies, `policies/` | here, as plain numbers |
| The sealed list, `conditions.json` | here, sealed in commit `193f498` and public since 29 December 2026 |
| Results | **none yet** |
| Second tries of a start | none |

## What is in the folder

| Path | What it holds |
|---|---|
| `src/go1_two_policies/settled.py` | every fixed number: conditions, training ranges, seeds, the rule's constants, bands, limits and the cap |
| `src/go1_two_policies/conditions.py` | builds the 49, holds them to what held out and plain mean, and writes the sealed list |
| `src/go1_two_policies/rule.py` | the failure rule |
| `src/go1_two_policies/records.py` | how every file is written and read: canonical JSON, hashes, the rollout file and its check |
| `src/go1_two_policies/reading.py` | holds everything to the seal, writes the runs into Prove, reads the three comparisons, and writes the words |
| `src/go1_two_policies/setup_check.py` | the three parts of the setup check |
| `src/go1_two_policies/rows.py` | the rows each start runs |
| `src/go1_two_policies/look.py` | the rule tried on the published tracks before it judges anything new |
| `src/go1_two_policies/cli.py` | the command `go1` |
| `src/go1_two_policies/policy_file.py` | a policy as plain numbers, read and written |
| `src/go1_two_policies/wiring.py` | start 1's six checks, and the planted fault each must catch |
| `src/go1_two_policies/ledger.py` | what the run may cost, one line at a time, and the cap |
| `src/go1_two_policies/guards.py` | everything a start is asked before it may begin |
| `src/go1_two_policies/launch.py` | starts, how each may end, and what the container does |
| `src/go1_two_policies/simulator/` | what needs the simulator or Modal: the compiled program, the image, the app. `copied/` holds three files of the sweep, byte for byte |
| `requirements-gpu.in`, `august-packages.txt` | what the container's lock file is made from: the packages by name, and every version the published sweeps ran with |
| `requirements-gpu.lock`, `robot-model.json` | every package of the container and every file of the robot model, each with its hash |
| `policies/` | the two policies as plain 32-bit numbers, and the list of their hashes |
| `conditions.json` | the sealed list: the 49 conditions, the seeds, the rule, the pass marks, and the hash of everything the run uses |
| `record/` | what the checks before the run and each start left, and the ledger |
| `tests/` | the tests. Every record they use is made up, and says so |
| `NOTICE` | the licences of what this folder uses |

## Tests

```bash
pip install . pytest
python -m pytest -m "not simulator and not mac_only"
```

These need no key and no GPU, and take some minutes: they ask Prove for every reading of their
made-up records. Run them in one process, not in parallel.

## Licence

MIT, as the rest of this repository: see [`LICENSE`](../LICENSE) and [`NOTICE`](NOTICE).
