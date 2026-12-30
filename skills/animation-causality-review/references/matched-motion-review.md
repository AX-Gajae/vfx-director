# Comparing a motion repair

Use this when someone reports an unreadable action, asks what changed, or wants
to reuse an earlier correction. A missing earlier render leaves the comparison
open. You can still review the current candidate on its own.

## Start and finish in the audience view

1. Watch the requested shot at intended size and speed, including the preceding
   cue and the next action. Write the verb you could identify before consulting
   the storyboard. Mark the first frame at which the intention becomes clear,
   the last readable frame and what takes attention away. Judge duration by
   playback and story context, without imposing a universal hold length.
2. Locate the earliest divergence. At the same shot frame check the character
   from the front for width, hand orientation and joint height. Add a side view
   for reach, spinal pitch, depth or weight over the feet. Derive those views
   from the saved evaluated scene when available and authorized. If a single
   angle hides the evidence, leave depth or contact unverified.
3. Pair before and after **within** each view. Match actor, shot frame, lens,
   camera transform, framing and magnification. Use a shared fixed crop with
   room for the whole trajectory. A moving crop that follows the wrist can
   erase hand drift. Keep a fixed floor feature in view for support questions.
   A deliberate retime needs both the original clock and labeled corresponding
   events. Comparing equal frame numbers alone cannot identify equivalent poses.
4. Return to the integrated shot. Check normal-speed readability, the entry
   and exit seams, prop ownership, gaze and continuity of light. An isolated
   walk cycle, gray-stage render or alternate route stays a study until the
   named cut contains it. Compare the actual export even if the study passed.

## What to isolate

| Audience observation | Diagnostic question |
| --- | --- |
| A character seems shorter after turning | Compare neutral front, back and profile references for proportions and garment coverage. Check foot support and pelvic pitch in profile before changing scale. A T-pose documents shape, not acting. |
| A walk feels like sliding | Follow attention, head, trunk, pelvis, pivot, first loaded step and opposite swing through arrival. Preserve purposeful side steps, carrying stances and individual posture. For a long skirt, correlate shoe alternation with the front hem and apron response. Hidden feet need a second view. Cloth motion alone cannot prove traction. |
| Arrival stalls and the next action rushes | Mark arrival, the awaited event and the first useful response. Check the gaze target while waiting, its transfer to the next task, spacing along the travel path, and the final replant. Preserve deliberate effort accents. |
| The hands are near the prop but the action is unclear | Follow approach, orientation, actual contact, transfer and release on the dressed mesh. Inspect the full intermediate arc for wrist folding, elbow reversal, sleeve collapse and changes in limb length. Separate visible silhouette from measured contact. |

## Give one actionable correction

Name the broad action, then narrow the disputed orientation, position, visible
outcome and duration. Separate what to keep from what to change. For example,
a courier should offer a key. Keep the planted step. Turn the key outward until
its teeth clear the sleeve in the audience view. Let the recipient look at it
before the fingers close. Check whether the gesture reads as an offer at 1×.

For a useful reference, identify the source, exact interval and transferable
mechanism. Refit contact and timing for the new body and prop. Identify whether
the example shows a technique, a proposed performance or a change already in
the cut. Record the current version and frames, observation, competing cause,
bounded correction, preserved beats and retest in the existing project record.

## Optional local comparison

For a requested comparison of existing constant-rate renders, use
[compare_motion.py](../scripts/compare_motion.py) with FFmpeg and ffprobe on
PATH (libx264 needed). From the skill folder, with a new output filename:

```sh
python scripts/compare_motion.py before.mp4 after.mp4 pair.mp4 \
  --before-first 101 --after-first 109 --start 113 --end 142
```

The first decoded pictures represent shot frames 101 and 109. The output
contains 30 left/right pairs, shot frames 113 through 142 inclusive. Both
origins default to 1. Use `--quarter` for one-quarter speed without extra
frames and `--crop X Y WIDTH HEIGHT` for the same even-pixel rectangle on
both inputs. Keep normal-speed footage for performance and original audio.

The script decodes local renders to check timing, dimensions and coverage.
It produces a silent diagnostic. It cannot infer the supplied origins, matching
cameras, in-image scale, repeated poses or whether a repair made the final cut.
Check those separately. Keep source media and outputs outside tracked files.

The JSON report includes SHA-256 values for both inputs and the diagnostic output,
the playback speed and the common frame interval. In a VFX Director checkout,
place the report in comparison.report in the observation packet for the after
render. Record camera_matched, retimed and event_alignment beside report.
The integration checks the three files again. Human annotations establish
the camera and event correspondence. A paired crop is never an audience pass.
