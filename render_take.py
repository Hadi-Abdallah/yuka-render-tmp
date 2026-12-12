# Render the whole take (frames 0-960) of room-tablet-v2.blend for the final video, one share per job:
#   blender -b room-tablet-v2.blend -t 4 -P render_take.py -- JOB JOBS        (env SPP, PCT, OUT=rend)
# Each frame is OUT/NNNN.exr plus its screen UV passes and depth in OUT/passes/NNNN_<pass>.exr
# (filmed_look.py), which post2.finish uses for the moire. Then: seg.py per range, concat, mux sound.wav.
import bpy, os, sys, time
sc = bpy.context.scene
job, n = map(int, sys.argv[sys.argv.index('--')+1:][:2])
out = os.path.abspath(os.environ.get('OUT', 'rend')); os.makedirs(out+'/passes', exist_ok=True)
sc.cycles.device = 'CPU'; sc.cycles.samples = int(os.environ.get('SPP', sc.cycles.samples))
sc.render.resolution_percentage = int(os.environ.get('PCT', 100))
s = sc.render.image_settings; s.media_type = 'IMAGE'; s.file_format = 'OPEN_EXR'; s.color_depth = '16'; s.exr_codec = 'ZIP'
fo = next(nd for nd in sc.compositing_node_group.nodes if nd.label == 'SCREEN PASSES')
fo.directory = out+'/passes/'
for f in list(range(sc.frame_start, sc.frame_end+1))[job::n]:
    p = f'{out}/{f:04d}.exr'
    if os.path.exists(p):
        continue
    fo.file_name = f'{f:04d}_'
    sc.frame_set(f); sc.render.filepath = p
    t = time.time(); bpy.ops.render.render(write_still=True); print('FRAME', f, round(time.time()-t, 1), flush=True)
