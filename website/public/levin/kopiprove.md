# Does the keel return to its original shape?

**Experiment plan for test 4.** We want to find out whether a bent keel moves closer to its original line as people or AI systems copy a ship. This is a proposed pilot. We have yet to register the experiment or collect any copies.

## What will be copied?

We choose six archived ships with a continuous keel and two distinct endpoints. We fix the source ID, centreline and control image before data collection. For each ship we prepare six starting images.

| What the copyist sees | Bent up | Unchanged | Bent down |
|---|---|---|---|
| Whole ship | +4% | 0 | −4% |
| Control with the same keel | +4% | 0 | −4% |

The percentage refers to the distance between the ends of the keel. In the control, the keel and the strokes immediately beside it stay in place. We move the remaining strokes to break up the overall shape while keeping the amount of ink, image size and stroke width constant. All three bends use the same control drawing. This lets us see whether the keel itself is smoothed just as much without the ship around it.

## Who makes the copies?

We start a separate chain for each cell and ship. This gives 36 chains of three copying steps each for every type of copyist. Each person takes part in one step of one chain. We assign participants at random to the open slots at each step. Each AI copy is made in a fresh session using the same model version, settings and instructions. We save random seeds where the model supports them. We report separate results for people and for each model.

“Copy the figure as accurately as you can.” Each copyist sees only the previous image. Within each group everyone uses the same format and tools. Nobody sees the original alongside the copy or knows about the bend. We archive every attempt, including broken keels and blank responses. We never replace a failed step with a new attempt.

## How do we measure the bend?

We place the left end of the keel at (0, 0) and the right end at (1, 0) by translation, rotation and uniform scaling. The original fixes the orientation. Reflections are excluded. Two readers mark the endpoints and centreline independently, blind to the starting variant, the previous step and the other reading. If either reader cannot identify the ends or follow one continuous line through the middle, we mark the copy as unreadable.

Let *x* run from 0 to 1 along the axis between the ends, with positive height upwards. Between *x* = 0.30 and 0.70 we set *w(x)* = sin²(π(*x* − 0.30)/0.40). Elsewhere *w* is zero. The initial bend changes the height by plus or minus 0.04 × *w*. Where details of the boat meet the keel in this region, their attachment points follow the bend in both conditions.

At 41 equally spaced cross-sections from 0.30 to 0.70 we measure the height difference between the copy and the unchanged original. We calculate **b = Σ(w × height difference) / Σ(w²)**. Exact copies of the three starting variants should give +0.04, 0 and −0.04. We use the mean of the two readings and also report each reader’s results.

## Which outcomes distinguish the explanations?

For each of the six originals we compare the three chains after the **third step**. Let *b+*, *b0* and *b−* be the final measurements for the upward, unchanged and downward starts. The fraction of the imposed bend that has disappeared is **R = 1 − (b+ − b−)/0.08**. Exact copying gives 0. If both bends disappear, the measure gives 1. A common upward or downward shift cancels out in the difference. We therefore also show all three final measurements relative to the original keel.

The primary comparison is **R for the ship minus R for the control**, with equal weight per original. We show the six paired differences and the mean for complete pairs. We also show how much the absolute value of each starting bend has moved towards zero. If two chains cross and end up far apart on opposite sides, R alone can give the impression of complete correction. Cross-sections along the hull, the two readers and the three steps are repeated measurements. The number of independent originals stays the same. We report the number of broken chains per condition. Where a final measurement is missing, we leave the difference for that original unresolved.

* If the bends persist, the result supports ordinary copying.
* If they disappear equally in both conditions, general smoothing could explain the result.
* If both bends move closer to the original keel in the ship than in the control, and the unchanged ships stay close to their starting shapes, this supports the idea that the surrounding ship guides copying. We look for this pattern in each original. A positive mean alone is insufficient.

A curved keel offers an additional test. Before data collection we flag starting images where the intervention straightens the keel. We measure this relative to the line joining the points at 0.30 and 0.70, using the same weight *w*. If those copies later bend back towards the original, they move in the opposite direction to simple straightening.

Six selected ships can tell us whether the experiment distinguishes these patterns and whether the deviation can be measured reliably. A confirmatory test needs new originals and separate chains. Even a clear result here concerns present-day copyists. The reach of a historical correction in years or kilometres remains an open question.
