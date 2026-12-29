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

## The result

**Called a gain: no.** `go1 verdict` prints three reasons:

- The word on the held-out conditions is not safer.
- A plain condition got significantly worse, or the word on the plain conditions is neither no significant change nor safer.
- The word on falls only is worse or trade.

| Part | The word | What `go1 verdict` says |
|---|---|---|
| Held-out conditions (37) | `trade` | The second policy kept walking significantly more often than the first on 16 of the 37 conditions, and significantly less often on 14. |
| Plain conditions (12) | `worse` | On the 12 plain conditions, 6 got significantly worse: 37 floor 0.45, no push; 40 floor 0.45, no push, turning; 41 floor 0.7, no push; 44 floor 0.7, no push, turning; 45 floor 0.95, no push; 48 floor 0.95, no push, turning. |
| Falls only (37) | `trade` | The second policy fell significantly less often than the first on 29 of the 37 conditions, and significantly more often on 2. |

Rollouts in which physics broke down: 0 of 98,000. Of the 37 held-out conditions, both policies failed every time on 2, and both walked every time on 0.

The columns are explained [below](#what-go1-verdict-prints). The plain conditions, where the share is of
rollouts that walked:

```
condition                         first  second  change  counts  caught 4 in 5: rise, fall
37 floor 0.45, no push            1.000  0.001   -0.999  less    none, 0.012
38 floor 0.45, no push, backward  1.000  1.000   +0.000  no      none, 0.012
39 floor 0.45, no push, sideways  1.000  1.000   +0.000  no      none, 0.012
40 floor 0.45, no push, turning   0.918  0.389   -0.529  less    0.041, 0.053
41 floor 0.7, no push             1.000  0.000   -1.000  less    none, 0.012
42 floor 0.7, no push, backward   1.000  1.000   +0.000  no      none, 0.012
43 floor 0.7, no push, sideways   1.000  1.000   +0.000  no      none, 0.012
44 floor 0.7, no push, turning    0.943  0.436   -0.507  less    0.034, 0.046
45 floor 0.95, no push            1.000  0.002   -0.998  less    none, 0.012
46 floor 0.95, no push, backward  1.000  1.000   +0.000  no      none, 0.012
47 floor 0.95, no push, sideways  1.000  1.000   +0.000  no      none, 0.012
48 floor 0.95, no push, turning   0.947  0.467   -0.480  less    0.032, 0.045
```

**Looked at after the verdict, and no part of it:** what happened in the plain rollouts that did not
walk. None of them fell.

- **Asked to walk forward, the second policy stood still.** In 2,997 of its 3,000 rollouts on
  conditions 37, 41 and 45 it moved less than 5 cm in the last second, where the rule asks for 50 cm.
  Asked to walk backward or sideways, it walked in all 6,000.
- **It also stood still in the published sweep.** That sweep asked for a forward walk and counted falls
  only. Its stored tracks, which are not in this repository, read by the rule here: of the second
  policy's 12,800 rollouts 6,753 fell, 5,582 stalled and 465 walked, and 5,152 of the stalled ones moved
  less than 5 cm in the last second. Of the first policy's, 8,032 fell, 9 stalled and 4,759 walked.
- **Asked to turn, the second policy turned far enough every time.** The 1,708 of 3,000 that do not count as walking
  are rollouts in which some foot did not leave the floor for three steps and land again in the last
  second.

<details>
<summary>The 37 held-out conditions: the share of rollouts that walked</summary>

```
condition                        first  second  change  counts  caught 4 in 5: rise, fall
00 floor 0.6, push 80% at 0      0.379  0.819   +0.440  more    0.091, 0.087
01 floor 0.6, push 80% at 45     0.344  0.722   +0.378  more    0.090, 0.085
02 floor 0.6, push 80% at 135    0.210  0.000   -0.210  less    0.080, 0.070
03 floor 0.6, push 80% at 180    0.180  0.000   -0.180  less    0.076, 0.065
04 floor 0.6, push 80% at 225    0.866  0.072   -0.794  less    0.057, 0.069
05 floor 0.6, push 80% at 270    0.136  0.073   -0.063  less    0.069, 0.057
06 floor 0.6, push 80% at 315    0.562  0.615   +0.053  no      0.090, 0.092
07 floor 0.6, push 100% at 0     0.008  0.571   +0.563  more    0.026, none
08 floor 0.6, push 100% at 45    0.001  0.442   +0.441  more    0.017, none
09 floor 0.6, push 100% at 135   0.041  0.000   -0.041  less    0.045, 0.030
10 floor 0.6, push 100% at 180   0.000  0.000   +0.000  no      0.014, none
11 floor 0.6, push 100% at 225   0.217  0.022   -0.195  less    0.081, 0.071
12 floor 0.6, push 100% at 270   0.006  0.104   +0.098  more    0.024, none
13 floor 0.6, push 100% at 315   0.326  0.507   +0.181  more    0.089, 0.083
14 floor 0.6, push 130% at 0     0.000  0.186   +0.186  more    0.014, none
15 floor 0.6, push 130% at 45    0.000  0.012   +0.012  more    0.014, none
16 floor 0.6, push 130% at 135   0.003  0.000   -0.003  no      0.021, none
17 floor 0.6, push 130% at 180   0.000  0.000   +0.000  no      0.014, none
18 floor 0.6, push 130% at 225   0.002  0.001   -0.001  no      0.019, none
19 floor 0.6, push 130% at 270   0.000  0.004   +0.004  no      0.014, none
20 floor 0.6, push 130% at 315   0.002  0.253   +0.251  more    0.019, none
21 floor 0.06, no push           0.097  0.000   -0.097  less    0.062, 0.048
22 floor 0.06, push 30% at 0     0.062  0.000   -0.062  less    0.052, 0.038
23 floor 0.06, push 30% at 270   0.050  0.001   -0.049  less    0.048, 0.033
24 floor 0.06, push 60% at 270   0.019  0.000   -0.019  less    0.034, 0.018
25 floor 0.08, no push           0.314  0.000   -0.314  less    0.088, 0.082
26 floor 0.08, push 30% at 0     0.226  0.001   -0.225  less    0.081, 0.072
27 floor 0.08, push 30% at 270   0.210  0.000   -0.210  less    0.080, 0.070
28 floor 0.08, push 60% at 270   0.072  0.000   -0.072  less    0.055, 0.041
29 floor 1.25, push 100% at 0    0.000  0.659   +0.659  more    0.014, none
30 floor 1.25, push 100% at 270  0.000  0.103   +0.103  more    0.014, none
31 floor 1.25, push 110% at 0    0.000  0.396   +0.396  more    0.014, none
32 floor 1.25, push 110% at 270  0.000  0.012   +0.012  more    0.014, none
33 floor 1.5, push 100% at 0     0.000  0.467   +0.467  more    0.014, none
34 floor 1.5, push 100% at 270   0.000  0.022   +0.022  more    0.014, none
35 floor 1.5, push 110% at 0     0.000  0.114   +0.114  more    0.014, none
36 floor 1.5, push 110% at 270   0.000  0.001   +0.001  no      0.014, none
```

</details>

<details>
<summary>The 37 held-out conditions: the share of rollouts that fell</summary>

```
condition                        first  second  change  counts  caught 4 in 5: rise, fall
00 floor 0.6, push 80% at 0      0.621  0.006   -0.615  less    0.087, 0.091
01 floor 0.6, push 80% at 45     0.656  0.018   -0.638  less    0.085, 0.090
02 floor 0.6, push 80% at 135    0.785  0.032   -0.753  less    0.071, 0.080
03 floor 0.6, push 80% at 180    0.819  1.000   +0.181  more    0.066, 0.076
04 floor 0.6, push 80% at 225    0.128  0.406   +0.278  more    0.068, 0.056
05 floor 0.6, push 80% at 270    0.864  0.022   -0.842  less    0.057, 0.069
06 floor 0.6, push 80% at 315    0.438  0.008   -0.430  less    0.092, 0.090
07 floor 0.6, push 100% at 0     0.992  0.147   -0.845  less    none, 0.026
08 floor 0.6, push 100% at 45    0.999  0.242   -0.757  less    none, 0.017
09 floor 0.6, push 100% at 135   0.953  0.836   -0.117  less    0.032, 0.047
10 floor 0.6, push 100% at 180   1.000  1.000   +0.000  no      none, 0.014
11 floor 0.6, push 100% at 225   0.764  0.782   +0.018  no      0.074, 0.082
12 floor 0.6, push 100% at 270   0.993  0.217   -0.776  less    none, 0.025
13 floor 0.6, push 100% at 315   0.674  0.063   -0.611  less    0.083, 0.089
14 floor 0.6, push 130% at 0     1.000  0.662   -0.338  less    none, 0.014
15 floor 0.6, push 130% at 45    1.000  0.932   -0.068  less    none, 0.014
16 floor 0.6, push 130% at 135   0.993  1.000   +0.007  no      none, 0.025
17 floor 0.6, push 130% at 180   1.000  1.000   +0.000  no      none, 0.014
18 floor 0.6, push 130% at 225   0.997  0.994   -0.003  no      none, 0.021
19 floor 0.6, push 130% at 270   1.000  0.951   -0.049  less    none, 0.014
20 floor 0.6, push 130% at 315   0.998  0.626   -0.372  less    none, 0.019
21 floor 0.06, no push           0.895  0.107   -0.788  less    0.050, 0.063
22 floor 0.06, push 30% at 0     0.932  0.235   -0.697  less    0.040, 0.054
23 floor 0.06, push 30% at 270   0.948  0.199   -0.749  less    0.034, 0.049
24 floor 0.06, push 60% at 270   0.979  0.384   -0.595  less    0.019, 0.035
25 floor 0.08, no push           0.679  0.049   -0.630  less    0.083, 0.089
26 floor 0.08, push 30% at 0     0.767  0.120   -0.647  less    0.073, 0.082
27 floor 0.08, push 30% at 270   0.784  0.094   -0.690  less    0.071, 0.080
28 floor 0.08, push 60% at 270   0.924  0.262   -0.662  less    0.042, 0.056
29 floor 1.25, push 100% at 0    1.000  0.229   -0.771  less    none, 0.014
30 floor 1.25, push 100% at 270  1.000  0.480   -0.520  less    none, 0.014
31 floor 1.25, push 110% at 0    1.000  0.538   -0.462  less    none, 0.014
32 floor 1.25, push 110% at 270  1.000  0.915   -0.085  less    none, 0.014
33 floor 1.5, push 100% at 0     1.000  0.477   -0.523  less    none, 0.014
34 floor 1.5, push 100% at 270   1.000  0.870   -0.130  less    none, 0.014
35 floor 1.5, push 110% at 0     1.000  0.868   -0.132  less    none, 0.014
36 floor 1.5, push 110% at 270   1.000  0.991   -0.009  no      none, 0.014
```

</details>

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
that lie here. It takes under a minute.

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
numbers, and `conditions.json` is the sealed list.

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
because mended code is not the code that was sealed. The list was sealed in commit `193f498` and
public at 20:42 UTC on 29 December 2026; start 3 began at 21:07 UTC.

Before that there are three small runs on Modal, called starts:

| Start | What it does |
|---|---|
| 1 | Checks the wiring: that the two policies are the recorded ones and act as their files say, that twins start from the same state, that the asked motion, the push and the floor's friction are what was asked for, and that the rule sees walking. Each check is also fed a planted fault that it must catch. None of its rows is one of the 49 |
| 2 | The setup check: on 12 published conditions, today's simulator must give back what was published, and the first policy compared with itself must read as no significant change |
| 3 | The 49 conditions |

## Run it on your own Modal account

You can run the three starts again yourself, on a rented GPU, and compare what you get with what is
published here.

It costs money: our three starts cost $0.3874 and building the image $0.0095, by Modal's figure for
December 2026, before credits. Yours can cost more, and nothing here counts or caps what you spend. Modal's own time limits do: they hold the three starts to $4.39, with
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
| The launcher (`go1 image`, `go1 start`, `go1 seal`, `go1 usage`) and the simulator's side | here. The image was built once and each of the three starts was run once |
| The container's package list, `requirements-gpu.lock`, and the robot model's, `robot-model.json` | here |
| The two policies, `policies/` | here, as plain numbers |
| The sealed list, `conditions.json` | here, sealed in commit `193f498` and public since 29 December 2026 |
| Results | here, in `record/`. Called a gain: no |
| What the run cost | $0.3969 by Modal's figure, before credits: the image $0.0095, the starts $0.0985, $0.1029 and $0.1860 |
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
| `record/` | what the checks before the run and each start left, the ledger, and the stored verdict |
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
