"""move_vertex.py <board> NET x y nx ny [NET x y nx ny ...]: move every track end and via of NET at (x, y) (within
2 um) to (nx, ny), so a router vertex can be nudged clear of a neighbour without breaking the chain."""
import sys, pcbnew
board = pcbnew.LoadBoard(sys.argv[1]); mm_val, name = pcbnew.ToMM, pcbnew.FromMM
args = sys.argv[2:]
for kdx in range(0, len(args), 5):
    net, xpos, ypos, norm_x, norm_y = args[kdx], *map(float, args[kdx + 1:kdx + 5])
    def at(pnt): return abs(mm_val(pnt.x) - xpos) < 0.002 and abs(mm_val(pnt.y) - ypos) < 0.002
    new = pcbnew.VECTOR2I(name(norm_x), name(norm_y)); num = 0
    for track in board.GetTracks():
        if track.GetNetname() != net: continue
        if track.GetClass() == 'PCB_VIA':
            if at(track.GetPosition()): track.SetPosition(new); num += 1
        else:
            if at(track.GetStart()): track.SetStart(new); num += 1
            if at(track.GetEnd()): track.SetEnd(new); num += 1
    assert num, (net, xpos, ypos)
    print('%s (%.4f,%.4f) -> (%.4f,%.4f): %d ends' % (net, xpos, ypos, norm_x, norm_y, num))
pcbnew.SaveBoard(sys.argv[1], board)
