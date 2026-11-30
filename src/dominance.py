import sys
from typing import Dict, Set

from cfg import CFG, BasicBlock


def eprint(*args, **kwargs):
    print(*args, file=sys.stderr, **kwargs)


class DominatorTree:
    def __init__(self, cfg: CFG):
        self.cfg = cfg
        self.dom: Dict[BasicBlock, Set[BasicBlock]] = {}
        self.idom: Dict[BasicBlock, BasicBlock] = {}
        self.dom_frontiers: Dict[BasicBlock, Set[BasicBlock]] = {}
        self.compute_dominators()
        self.compute_idom()
        self.compute_dominance_frontiers()

    def compute_dominators(self):
        """
        Computes the dominators for each basic block.
        """
        self.dom.clear()

        for i, bb in enumerate(self.cfg.blocks.values()):
            if i == 0:
                self.dom[bb] = {bb}
            else:
                self.dom[bb] = set(self.cfg.blocks.values())

        iterating = True
        while iterating:
            iterating = False
            # Ignore entry block: all other blocks has well-defined predecessors,
            # and entry block dominator is always but itself anyway
            #
            # TODO: reverse post order
            blocks = iter(self.cfg.blocks.values())
            next(blocks)
            for bb in blocks:
                eprint(f"{bb}, {bb.predecessors}")
                inter_pred_dom = set.intersection(
                    *(self.dom[p] for p in bb.predecessors)
                )
                new_dom = {bb} | inter_pred_dom
                if new_dom != self.dom[bb]:
                    self.dom[bb] = new_dom
                    iterating = True

    def compute_idom(self):
        """
        Computes the immediate dominator for each basic block.
        Assumes dominators are already calculated
        """
        from collections import deque

        self.idom.clear()
        for bb in self.cfg.blocks.values():
            if self.dom[bb] == set() or self.dom[bb] == {bb}:
                pass
            else:
                bfs_queue: deque[BasicBlock] = deque(bb.predecessors)
                while len(bfs_queue) != 0:
                    ptr = bfs_queue.popleft()
                    if ptr == bb:
                        pass
                    else:
                        if ptr in self.dom[bb]:
                            self.idom[bb] = ptr
                            break
                        else:
                            bfs_queue.extend(ptr.predecessors)

    def compute_dominance_frontiers(self):
        """
        Computes the dominance frontiers for each basic block.
        Assumes both dominator and immediate dominator already calculated.
        """
        import sys

        def eprint(*args, **kwargs):
            print(*args, file=sys.stderr, **kwargs)

        self.dom_frontiers.clear()
        for bb in self.cfg.blocks.values():
            eprint(f"{bb.label}: dom = {self.dom[bb]}")
            eprint(f"{bb.label}: idom = {self.idom.get(bb, None)}")

        def bfs_check_if_cycle(bb: BasicBlock) -> bool:
            """
            strict dominance helper
            damn this is expensive
            """
            from collections import deque

            visited = set()
            queue = deque(bb.predecessors)
            while len(queue) > 0:
                p = queue.popleft()
                visited.add(p)
                if p == bb:
                    return True
                queue.extend(fresh for fresh in p.predecessors if fresh not in visited)
            return False

        for bb in self.cfg.blocks.values():
            if len(bb.predecessors) > 1:
                eprint(f"Maybe {bb.label} is df to some of {bb.predecessors}?")
                for pred in bb.predecessors:
                    ptr = pred
                    # BB has multiple predecessor,
                    # meaning immediate dominator shall be well-defined
                    while bb in self.idom and ptr != self.idom[bb]:
                        self.dom_frontiers[ptr] = self.dom_frontiers.get(ptr, set()) | {
                            bb
                        }
                        ptr = self.idom[ptr]
                if bfs_check_if_cycle(bb):
                    self.dom_frontiers.setdefault(bb, set()).add(bb)
        eprint(f"dom_frontiers {self.dom_frontiers}")
