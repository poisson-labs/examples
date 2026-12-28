"""Every fixed number of the example, in one place. No other file repeats one.

The conditions, the training ranges, the seeds, the failure rule's constants, the setup check's
bands, the rows and pass marks of the first start, the time limits, the prices and the cap.
This file imports nothing.
"""

# ---------------------------------------------------------------- the robot, as the two policies were trained

MASS_KG = 12.743448                 # the trunk's subtree mass in the robot model
GRAVITY_M_S2 = 9.81
GPU = "A100-80GB"
MENAGERIE_COMMIT = "1b86ece576591213e2b666ebf59508454200ca97"

# What each training run could have drawn. A kick is told by how long it lasts and the momentum it carries.
TRAINING_RANGES = {
    "v0": {"friction": [0.4, 1.0], "longest_kick_s": None, "most_kick_momentum_m_s": None,
           "forward_m_s": 1.5, "left_m_s": 0.8, "turn_rad_s": 1.2},
    "v1": {"friction": [0.1, 1.0], "longest_kick_s": 0.2, "most_kick_momentum_m_s": 1.162,
           "forward_m_s": 1.5, "left_m_s": 0.8, "turn_rad_s": 1.2},
}

# ---------------------------------------------------------------- the 49 conditions

# The asked motion: forward and left in m/s, turn in rad/s.
MOTIONS = {"forward": (1.0, 0.0, 0.0), "backward": (-0.75, 0.0, 0.0), "sideways": (0.0, 0.4, 0.0), "turning": (0.0, 0.0, 0.6)}

PUSH_START_S = 2.0
PUSH_LENGTH_S = 0.5

# Each block: (set, block, [(friction, push in % of weight, direction in degrees or None, motion), ...]).
BLOCK_A = [(0.6, percent, direction, "forward") for percent in (80, 100, 130) for direction in (0, 45, 135, 180, 225, 270, 315)]
BLOCK_B = [(friction, percent, direction, "forward") for friction in (0.06, 0.08)
           for percent, direction in ((0, None), (30, 0), (30, 270), (60, 270))]
BLOCK_C = [(friction, percent, direction, "forward") for friction in (1.25, 1.5) for percent in (100, 110) for direction in (0, 270)]
PLAIN = [(friction, 0, None, motion) for friction in (0.45, 0.7, 0.95) for motion in MOTIONS]
BLOCKS = [("held-out", "A", BLOCK_A), ("held-out", "B", BLOCK_B), ("held-out", "C", BLOCK_C), ("plain", "plain", PLAIN)]
HELD_OUT_CONDITIONS = 37
PLAIN_CONDITIONS = 12
ROLLOUTS_PER_CONDITION = 1000
LIST_SHA256 = "9a056c02f239deeea2e3a59b0e67245e2369a031d12b692644af772a4bbfca74"     # of the 49, written alone

# ---------------------------------------------------------------- seeds

SEEDS = {
    "new": {"first": 5000000, "per_condition": 1000},
    "setup_published": {"first": 1000000, "per_condition": 32},
    "setup_fresh": {"first": 6000000, "per_condition": 1000},
    "repeat_published": {"first": 6100000, "per_condition": 32},
    "repeat_fresh": {"first": 6200000, "per_condition": 1000},
    "start_1": {"first": 7000000, "per_condition": 1000},
}
SALT = "go1-two-policies-1"
SETUP_SALTS = {"first": "go1-two-policies-setup-1", "repeat": "go1-two-policies-setup-2"}

# The published grid the setup check's conditions lie on: 20 frictions from 0.05, 20 pushes from 10% of weight.
GRID_FRICTION_STEP = 0.05
GRID_PUSH_STEP = 10
GRID_PUSHES = 20
PUBLISHED_ROLLOUTS = 32
PUBLISHED_PUSH_DIRECTION_DEG = 90

# ---------------------------------------------------------------- the failure rule

RULE = {
    "lowest_body_m": 0.15, "most_tilt_deg": 60.0, "steps": 250, "step_s": 0.02, "last_second_from_step": 200,
    "off_floor_steps": 3, "landings_per_foot": 1, "share_of_asked": 0.5, "most_drift_m": 0.2,
    "most_breakdown_share": 0.01,
}
PLACES = 6                          # every measurement is rounded to this many decimals before it is judged or stored
FEET = ("fr", "fl", "rr", "rl")     # front right, front left, rear right, rear left: the simulator's own order

# ---------------------------------------------------------------- the reading

PROVE = {"version": "0.7.5", "method": "mcnemar_bh", "level": 0.05, "accepted_change": 0.1, "event": "walked",
         "second_event": "fell", "counts": "holm_one_sided", "direction": "holm_one_sided_direction"}
PROVE_SCHEMA = "poisson-prove.diff/1"
PROVE_VERDICT_RULE = "holm-one-sided"
PROVE_PERMUTATIONS = 1              # changes only keys that are never read
OUTCOMES = ("walked", "fell", "stalled")
FAILURES = ("fell", "stalled")
SUCCESSES = ("walked",)

WHEN_NOT_A_GAIN = [
    "The word on the held-out conditions is not safer.",
    "A plain condition got significantly worse, or the word on the plain conditions is neither no significant change nor safer.",
    "The word on falls only is worse or trade.",
    "Physics broke down in more than 1 in 100 rollouts of a condition.",
    "A check has no stored pass, or its plant passed.",
    "The setup check failed twice.",
]

# ---------------------------------------------------------------- the setup check

# Twelve published conditions: friction, push in % of weight, and the published falls of 32 for each policy.
SETUP_CONDITIONS = [(0.05, 10, 28, 4), (0.05, 30, 32, 9), (0.10, 10, 11, 0), (0.15, 60, 19, 0), (0.20, 80, 28, 2), (0.30, 70, 14, 0),
                    (0.30, 100, 28, 21), (0.50, 80, 14, 0), (0.60, 90, 24, 1), (0.60, 100, 22, 15), (0.80, 100, 14, 7), (1.00, 110, 30, 19)]
SETUP_FIRST_CONDITION = 100         # the twelve are numbered 100 to 111 in a rollout file
SETUP_V0_BAND = [226, 302]
SETUP_V1_BAND = [44, 112]
SETUP_ONE_CONDITION_LEVEL = 0.01
SETUP_ONE_CONDITION_TESTS = 24
SETUP_TWIN_LEVEL = 0.01
SETUP_REPEATS_ALLOWED = 1
SETUP_TWIN_ROLLOUTS = 1000

# ---------------------------------------------------------------- the one look, and the published falls

LOOK_FILE = "tracks-06400.npz"
LOOK_COLUMNS = (640, 672)           # friction 0.6 with a 10% push, the first policy: 32 published rollouts
LOOK_CONDITION = "floor 0.6, push 10% at 90, v0"
LOOK_LEAST_WALKED = 31
RULE_FALLS = {"v0": 8032, "v1": 6753}               # the rule's own totals on the two published sweeps
RULE_MOST_FALLS_NOT_PUBLISHED = 3

# ---------------------------------------------------------------- the first start: its rows and its pass marks

START_1_CHECKS = ["two policies", "twins start the same", "asked motion", "push", "floor", "rule"]
STORED_CHECKS = ["held-out list", "plain list", "sealed file", "plain arrays", "seeds", "failure rule", "breakdowns",
                 "identical policies", "fails less", "standing still", "nothing worse", "counted conditions", "the cap"]
PASS_MARKS = {"action_within": 0.01, "friction_within": 0.000001, "push_direction_within_deg": 0.5, "push_first_step": [101, 102],
              "push_size_within_share": 0.001, "push_steps": [25, 26], "rule_least_walked": 180, "rule_rollouts": 200}

NO_CUT_STEP = 10000                 # a real row's force is never cut
PUBLISHED_ROW = (0.6, 10, 90, "forward")            # the condition the rule is tried on: friction 0.6, a 10% push from the left
MOTION_ROWS = 32                    # of each motion, for each policy
HELD_FRICTIONS = (0.06, 0.6, 1.25, 1.5)
HELD_DIRECTIONS = (0, 45, 90, 135, 180, 225, 270, 315)
HELD_PERCENTS = (20, 40)            # sizes no condition uses
HELD_REPEATS = 2
NO_PUSH_ROWS = 8
PUSH_PLANT_DIRECTIONS = (0, 135, 180, 270)
PUSH_PLANT_PERCENT = 20
PUSH_PLANTS = {"direction": 90, "percent": 10, "start_s": 1.0, "cut_step": 111}
FLOOR_PLANTS = [((0.06, 1.25, 1.5), 0.6), ((1.25, 1.5), 1.0)]       # (asked frictions, the friction applied in their place), 4 rows each
FLOOR_PLANT_ROWS = 4
FLOOR_PLANT_PUSH = (20, 90)
MOTION_PLANT_ROWS = 8               # of backward, sideways and turning, each given forward
TWIN_PLANT_ROWS = 8

# What the first start's checks judge by, beyond the eight pass marks.
POLICY_INPUTS = 1024                # inputs each policy acts on, scaled by its own mean and spread
TWIN_STEP = 10                      # the step at which the two batches' twins are compared
TWIN_APART_M = 0.001
TWIN_APART_SHARE = 0.5
MOTION_LEAST_KEPT = 16              # of a policy's 32 rows of one motion
PUSH_EARLIEST_STEP = 101            # the first step a push at 2.0 s can be on
EARLY_PUSH_EARLIEST_STEP = 51       # and one at 1.0 s
RULE_LEAST_KEPT = 180               # of the 200 rows the rule is tried on
KEPT_SHARE = 0.5                    # of each slice of the held rows, and of each kind of plant
MOST_CONTACTS = 32768               # the size of the simulator's contact list

# ---------------------------------------------------------------- batches

BATCH_ROWS = 1600
FILLER = {"friction": 0.6, "push_percent": 0, "push_direction_deg": None, "motion": "forward", "seed": 0}    # a held robot of no condition
BATCHES = {1: 2, 2: 17, 3: 62}

# ---------------------------------------------------------------- time, money and the cap

LIMIT_S = {0: 400, 1: 600, 2: 800, 3: 1700}         # 0 is the image build
# A start: its limit, a handover of 30 s, twice a start-up of 300 s and a wind-down of 5 s, and 30 s.
# The image build: its limit, a start-up that Modal's client holds to the same 400 s, and 114 s.
SET_ASIDE_S = {0: 914, 1: 1270, 2: 1470, 3: 2370}
STARTUP_LIMIT_S = 300
SCALEDOWN_S = 5
HANDOVER_S = 30
USD_PER_SECOND = 0.000747
ALLOWANCE = 1.15
IMAGE_SET_ASIDE_USD = "0.0900"
CAP_USD = "5.0000"
