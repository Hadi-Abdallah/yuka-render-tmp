# Room clip: working files
Goal: 27 s, 648 frames, 24 fps, 1080x1920, must look 100% filmed: laptop + phone in a blue/violet room. Sound: make_sound.py (see "Filmed look" below).
## Setup on Linux
1. Blender 5.3 (linux x64) from download.blender.org, verify the sha256. ffmpeg. pip install opencv-python-headless numpy.
2. `python setup.py` (unpacks webp textures to png, recordings to cap24/).
3. `python dl.py "" american_walnut_veneer,smoked_walnut_veneer,black_oak_veneer,dark_wood` (Poly Haven CC0, creates assets-polyhaven/tex).
4. Test: `LEFT=none MUGV=2 PCT=45 SPP=16 OUT=t/ blender -b -P room2.py -- 10,440` then `python post2.py t t.png`.
Env: LEFT=none, MUGV=1..4, PCT, SPP, BORDER=x0,x1,y0,y1 (crop render), SAVE=1 (writes pk/room.blend, packed).
render.yml.txt is the 20-job GitHub Actions render (put it at .github/workflows/render.yml on a branch called mix-video together with pk/room.blend, render.py, seg.py, post2.py, tone.py, phone.mp4, laptop.mp4). It has not run yet. Ask the owner before starting it, and remind them to make the repo private when it finishes.
## Open items
1. Used-mug option: owner chose 4 (most worn). Build with MUGV=4.
2. Palm and finger marks: checked, good.
3. Webcam strip: checked, made fully dark.
3b. Laptop lid looked like it floated over the base (separate glowing hinge bar under the bezel). Fixed in room2.py: lid has a hinge cover going down into the base across the hinge span; old hinge bar hidden. Small gaps at the outer ends are kept (owner: those are normal).
4. pk/room.blend built (LEFT=none MUGV=4 SAVE=1), test frames 10 and 324 from it via render.py look right (~100 s/frame on 4 cores). Next: owner says yes, then start the render and deliver.
Note: cropped EXRs (BORDER) read as black through ffmpeg; load them in Blender instead. Full frames are fine.
Approved, do not change: books, no plant, trackpad position, mug size, coffee traces, warm shelf light.
Camera move: owner asked for a seamless loop. Path now ends at rest on the opening pose (frame 648 == frame 0); phone close-up key moved 24.6 -> 22.8 s; shake fades into its start over the last 3 s; screen band step is 2*pi*22/648 so it loops too. Screen recordings themselves do not loop (empty cup -> finished drink).
Send progress images often; keep usage economical.

# Second desk + iPad (branch codex/tablet-room-preview)
Added in another session (Codex, Nov 29-30): a second desk in the same room ("Second desk | YukaLab" collection, around x=16, y=1.55, top z=-0.32) with an iPad on a low folding cover, a drawer, a blue pen, a used pencil, a plastic chair, and an open green "Pedia" notebook with French ruling and ringed sheets. The iPad plays tablet.mp4 (Dar Al Otoor perfume site, 1376x1032). The desk lamp was removed; the bounce light is neutral.
## Rebuild (verified identical: 1111 objects, same positions/vertex counts as the Codex file)
1. `python fetch_room_assets.py room-assets` (Poly Haven CC0: plastic_monobloc_chair_01, stationery_supplies).
2. `blender -b room.blend --python-exit-code 1 -P rebuild_tablet_scene.py` -> writes room-tablet-v2.blend next to room.blend (~20 s, seeded, deterministic). Needs laptop.mp4, phone.mp4, tablet.mp4 next to it.
3. Review stills: `blender -b room-tablet-v2.blend -P render_pedia_review.py` (frames 924 and 931, writes notebook-review/).
preview-codex/ has the last two review stills (made before the final notebook-crease fix) and the Pedia cover reference.
Continue from here: the owner works with Claude only from now on.
## Claude session (Dec 11)
- Blender 5.3.1 used (5.3.0 is not needed). The rebuild gives 1112 objects (982 room + 130 second desk); the 1111 above was probably a miscount.
- Notebook: pupil's French maths homework in blue ballpoint (`python3 pedia_handwriting.py` -> tex/pedia-handwriting.png, font fonts/PlaywriteFRTrad.ttf, OFL). Orientation kept: it reads upright from the chair side (camera side). `PEDIA_TURN=180` turns it for tests.
- Curtain: cloth-simulated linen on a rod with ring clips. `blender -b --factory-startup -P curtain_sim.py` (~3 min) -> tex/curtain-drape.npz (committed, so the rebuild does not re-simulate). Texture: Poly Haven rough_linen 2k (fetch_room_assets.py downloads it).
- Quick previews (~25-45 s per view): `blender -b room-tablet-v2.blend -P preview_second_desk.py -- desk,pedia,room,curtain` (PCT, SPP, HQ=1 for full quality ~7 min/view; OUT dir, default preview/).
- Realism pass (second_desk_realism.py, run by the rebuild before it saves): scanned natural walnut veneer top (oil finish, satin coat, front-edge polish, hairline scratches), orange-peel powder coat with floor scuffs, OLED + glossy AR glass iPad display (DISPLAY_NITS, default 200; any video is letterboxed into the 4:3 panel), bead-blasted aluminium, clear hexagonal ballpoint with posted blue cap, yellow/black striped HB pencil, used eraser with crumbs, white braided USB-C cable simulated with friction from the iPad over the back edge to a charger on a type G floor power strip. Paper has fibres, pen grooves, show-through and handling grey.
- New preview views: tablet, cable, legs.
## Hand on the touchpad (Claude, Dec 11)
The user's right hand works the Dell touchpad in sync with laptop.mp4. Nothing was recorded by the owner: everything is derived from the screen recording.
- `python3 track_cursor.py` -> tex/cursor-track.json: cursor tip in all 648 frames (masked template match), pauses, 13 clicks (frame of the visible change).
- `python3 hand_motion.py` -> tex/finger-path.json: index fingertip path on the 11.6 x 4.6 cm touch area (pointer acceleration G(v)=150+v px/cm, lift-and-reposition if a stroke would leave the pad; none is needed for this recording), fingertip floating a few mm in long pauses, clicks = thumb on the left physical button 2 frames before the visible change (several clicks come 2 frames after the cursor stops, too soon for tap-to-click).
- hand_build.py: CC0 "Hand - Realistic" from Blender Studio's Human Base Meshes (fetch_room_assets.py downloads and checks the bundle), custom rig and skin weights, nails fitted to the fingertips. hand_pose.py: pose helpers.
- hand_scene.py: hand placement (wrist on the desk, yaw follows the pad position, the hand follows the fingertip slowly and the finger does the rest by IK; the hand shifts forward where the thumb has to reach the button), forearm and upper arm out to the right edge of the frame, charcoal knit sleeve (Poly Haven jersey_melange scan, ribbed cuff), skin (random-walk SSS, mottling, lighter palm, knuckle tone, pores, crease lines), nails.
- Previews: `blender -b room-tablet-v2.blend -P hand_preview.py -- film:330,close:450` or ranges `film:150-262` (OUT, PCT, SPP; NOPHONE=0 keeps the phone). The phone + stand are hidden by default: the owner suggested hiding/moving them and bringing the camera closer, since the arm passes where the stand is. `close` is a nearer camera (0.55,-4.9,2.55).
- Skin: light wheat (owner's tone, SKIN_SRGB in hand_scene.py), dry and matte (owner: no shine), fine dark hair on the wrist, back of the hand and first finger segments (particle hair, HAND_HAIRS env, default 5200). Fingers filled out ~6% and tendons softened (fill_out in hand_build.py). The wrist floats 8 mm over the desk; the thumb rests over the left button and the hand moves forward a little around each click. Sleeve colour: HueSaturation in knit_material().
- `macro` view in hand_preview.py: close look at the hand (55 mm).
- Dec 11, later: the owner rated the CG hand 1/10 (it also went into the laptop: fixed, no part penetrates in any frame now). Decision: use the owner's REAL hand, filmed with a phone, composited into the render. `python3 make_hand_guide.py` -> hand-guide.mp4 (not committed): 4 s countdown, white sync frame, laptop.mp4 with a red ring on the cursor and a closing yellow ring before each tap. The owner plays it full screen on their laptop, keeps their pointer on the ring and taps when it closes, while a fixed phone films the hand from behind the right shoulder. Next: camera pose from their trackpad corners (PnP) -> matching Blender camera relative to the Dell pad, hand matte (video segmentation), sync via the white frame, time-warp to the cursor track, grade + contact shadow, handheld shake added in post over the whole frame. The CG hand code stays (hand_*.py) as a fallback.

## Filmed look (Claude, Dec 12): the hand is shelved; these replace it
Whole take: frames 0-960 (40 s). rebuild_tablet_scene.py execs filmed_look.py last (guarded against applying twice).
- Shake: shake_from_video.py measured the owner's own handheld phone video (calm parts only, rotation from
  feature tracking) -> tex/handheld-shake.json (angles only). Scaled to ~0.17 deg rms, soft-limited at 0.45 deg.
  Replaces room2.py's noise shake on 0-648 and continues over the second desk.
- One autofocus hunt, frames ~525-560 (focus overshoots and settles, slight lens breathing).
- Phone: screen off (black glass) until 20.8 s, a notification lights it (tex/lockscreen*.png from lockscreen.py,
  fonts/ are OFL), dims at 25.0 s, off at 25.7 s. render.py (old room.blend take) would overwrite pscreen: do not use it on room-tablet-v2.blend.
- Screens: the render writes screen UV AOVs + depth (File Output node 'SCREEN PASSES' -> passes/NNNN_<pass>.exr);
  moire.py (called by post2.finish) samples each panel's sub-pixel grid at the camera pixels, only where in focus.
  tex/camera-frames.json (lens/focus/f-number/pose per frame) is written by filmed_look.camera_table().
- Sound: make_sound.py (room tone, laptop fan, handling from the camera motion, the phone's vibration on its stand at 20.8 s).
- Final take: .github/workflows/take.yml (manual start only): rebuild, render_take.py in 24 jobs, finish_frames.py
  (post2 + moire -> PNG) per job, then encode with the sound. Needs pip OpenEXR for the passes.
- Library: library_realism.py (exec'd before filmed_look): same books and order, but not flush (depth/skew/gaps),
  rounder spines with a varnish sheen, per-volume age, worn head/tail, gold foil partly metallic, stamping pressed in,
  dust on what faces up, two smaller volumes lying flat in the bottom-right compartment.
- Desk layout (desk_layout.py, exec'd before filmed_look): phone + stand 13 cm right of where room2.py put them
  (beside the laptop's corner, turned to the chair); camera keys 0-648 re-planned: the moves in (7.6, 12, 22.8 s)
  go to the laptop screen, the phone's screen centre sits on the right frame edge (about half of it in).
  The shelves' light strips are off.
