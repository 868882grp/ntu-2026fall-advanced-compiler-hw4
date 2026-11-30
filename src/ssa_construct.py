import sys
from collections import defaultdict
from typing import TypeGuard

from bril import (
    Const,
    EffectOperation,
    Function,
    Instruction,
    Label,
    ValueOperation,
)
from cfg import CFG, BasicBlock
from dominance import DominatorTree


class PhiFunction(Instruction):
    def __init__(self, dest: str):
        self.op = "phi"
        self.args: list[str] = []
        self.labels: list[str] = []
        self.dest = dest
        self.type: str


def eprint(*args, **kwargs):
    print(*args, file=sys.stderr, **kwargs)


def is_phi(instr: Instruction, phi: str) -> TypeGuard[ValueOperation]:
    return isinstance(instr, ValueOperation) and instr.op == phi


class Ssa(str):
    version: int

    def __new__(cls, value: str, version: int = 0):
        instance = super().__new__(cls, value)
        instance.version = version
        return instance


def construct_ssa(function: Function):
    """
    Transforms the function into SSA form.

    The judge is naive: all pure local assignments must also be SSA,
    meaning "global" i.e. variables with upper exposed usages are only for phi insertion
    """
    cfg = CFG(function)
    dom_tree = DominatorTree(cfg)

    # Step 1: Variable Definition Analysis
    defined_in, global_variables = collect_definitions(cfg)

    # Step 2: Insert φ-Functions
    insert_phi_functions(cfg, dom_tree, defined_in, global_variables)

    # Step 3: Rename Variables
    rename_variables(cfg, dom_tree)

    # After transformation, update the function's instructions
    reconstruct_instructions(cfg, function)


def collect_definitions(
    cfg: CFG,
) -> tuple[dict[str, set[BasicBlock]], set[str]]:
    """
    Collects the set of basic blocks in which each variable is defined.
    """
    global_variables: set[str] = set()
    defined_in: dict[str, set[BasicBlock]] = {}
    for bb in cfg.blocks.values():
        varkill: set[str] = set()
        for instr in bb.instructions:
            if isinstance(instr, ValueOperation):
                for arg in instr.args:
                    if arg not in varkill:
                        global_variables.add(arg)
                assert instr.dest
                varkill.add(instr.dest)
                defined_in.setdefault(instr.dest, set()).add(bb)
            elif isinstance(instr, Const):
                assert instr.dest
                varkill.add(instr.dest)
                defined_in.setdefault(instr.dest, set()).add(bb)
            elif isinstance(instr, EffectOperation):
                for arg in instr.args:
                    if arg not in varkill:
                        global_variables.add(arg)

    return defined_in, global_variables


def insert_phi_functions(
    cfg: CFG,
    dom_tree: DominatorTree,
    defined_in: dict[str, set[BasicBlock]],
    global_variables: set[str],
):
    """
    Inserts φ-functions into the basic blocks.
    """
    from collections import deque

    for var_name in global_variables:
        if var_name not in defined_in:
            # "global" is ackchyually "upper exposed usages"
            # in particular function arguments are "global" without any definition within any of the BBs
            continue

        modified_globals_blocks = deque(defined_in[var_name])
        # eprint(
        #     f"var_name={var_name}, defined_in={defined_in[var_name]}, modified_globals_blocks={modified_globals_blocks}"
        # )
        while len(modified_globals_blocks) > 0:
            bb = modified_globals_blocks.popleft()
            for df in dom_tree.dom_frontiers.get(bb, set()):
                phi_instrs = enumerate(
                    instr
                    for instr in df.instructions
                    if isinstance(instr, PhiFunction) and instr.dest == var_name
                )
                phi_idx, phi_instr = next(
                    phi_instrs,
                    (-1, PhiFunction(var_name)),
                )

                if phi_idx < 0:
                    phi_idx = 0
                    for instr in df.instructions:
                        if isinstance(instr, Label):
                            phi_idx += 1
                            continue
                        else:
                            break
                    df.instructions.insert(phi_idx, phi_instr)
                    modified_globals_blocks.append(df)


def rename_variables(cfg: CFG, raw_dom_tree: DominatorTree):
    """
    Renames variables to ensure each assignment is unique.
    """

    dom_tree_graph: dict[BasicBlock, list[BasicBlock]] = defaultdict(list)
    for bb in cfg.blocks.values():
        if bb in raw_dom_tree.idom:
            idom = raw_dom_tree.idom[bb]
            dom_tree_graph[idom].append(bb)
    eprint(f"tree: {dom_tree_graph}")

    for bb in cfg.blocks.values():
        for instr in bb.instructions:
            if isinstance(instr, PhiFunction):
                instr.dest = Ssa(instr.dest)
            elif isinstance(instr, ValueOperation):
                assert instr.dest
                instr.dest = Ssa(instr.dest)
                instr.args = [Ssa(arg) for arg in instr.args]
            elif isinstance(instr, Const):
                assert instr.dest
                instr.dest = Ssa(instr.dest)
            elif isinstance(instr, EffectOperation):
                instr.args = [Ssa(arg) for arg in instr.args]
            elif isinstance(instr, Label):
                pass

    # serial number for each name
    counters: dict[str, int] = defaultdict(lambda: 1)
    # variable assignments that are visible
    stacks: dict[str, list[int]] = defaultdict(lambda: [0])

    def new_name(name: str) -> Ssa:
        nonlocal counters, stacks
        i = counters[name]
        counters[name] += 1
        stacks[name].append(i)
        return Ssa(name, i)

    def rename(bb: BasicBlock):
        for instr in bb.instructions:
            if isinstance(instr, PhiFunction):
                eprint(f"phi {instr.dest}")
                instr.dest = new_name(instr.dest)
                eprint(f"phi {instr.dest}")
        for instr in bb.instructions:
            if isinstance(instr, (EffectOperation, ValueOperation)):
                instr.args = [Ssa(arg, stacks[arg][-1]) for arg in instr.args]
            if isinstance(instr, (Const, ValueOperation)):
                assert instr.dest
                assert isinstance(instr.dest, str)
                instr.dest = new_name(instr.dest)
        for s in bb.successors:
            for instr in s.instructions:
                if isinstance(instr, PhiFunction):
                    eprint(f"wutttt: {instr}")
                    instr.labels.append(bb.label)
                    assert instr.dest
                    assert isinstance(instr.dest, str)
                    instr.args.append(Ssa(instr.dest, stacks[instr.dest][-1]))
        for s in dom_tree_graph[bb]:
            rename(s)
        for instr in bb.instructions:
            if isinstance(instr, (Const, ValueOperation, PhiFunction)):
                assert instr.dest
                assert isinstance(instr.dest, str)
                stacks[instr.dest].pop()

    rename(cfg.entry_block)


def reconstruct_instructions(cfg: CFG, function: Function):
    """
    Reconstructs the instruction list from the CFG after SSA transformation.
    """
    import string
    import typing
    from typing import cast

    def find_ssa_tok():
        alphabet = string.ascii_letters + string.digits
        index = 0
        tok: str = ""
        while True:
            if index >= len(alphabet):
                index = 0
                tok += alphabet[0]
            else:
                tok = tok[:-1]
                tok += alphabet[index]
                index += 1
            yield tok

    ssa_tok: str
    gen = find_ssa_tok()
    while True:
        ssa_tok = next(gen)
        if any(
            ssa_tok in cast(str, instr.dest)
            for bb in cfg.blocks.values()
            for instr in bb.instructions
            if isinstance(instr, (ValueOperation, Const))
        ):
            pass
        else:
            break

    def ssa_name(name: Ssa) -> str:
        return f"{name}_{ssa_tok}_{name.version}"

    def bfs_find_type(phi: PhiFunction, cfg: CFG) -> str:
        """
        Given phi function, figure out what the actual type is,
        via traversing the labeled predecessors
        """
        from collections import deque

        eprint(f"typing {phi.dest}")
        eprint(f"candidates {phi.labels}")
        ty: str | None = None

        def typing_via_blocks() -> None | str:
            queue = deque(cfg.blocks[label] for label in phi.labels)
            visited = set()
            ty: str | None = None
            while len(queue) > 0:
                bb = queue.popleft()
                visited.add(bb)
                for instr in reversed(bb.instructions):
                    # TODO utilize/fill-in the phi along the way?
                    eprint(f"typing {phi.dest} in bb {bb.label}, instr {instr}")
                    if (
                        isinstance(instr, (ValueOperation, Const))
                        and instr.dest == phi.dest
                    ):
                        ty = instr.type
                        eprint(f"{phi.dest} has type {ty}")
                        return instr.type
                queue.extend(fresh for fresh in bb.predecessors if not fresh in visited)

        ty = typing_via_blocks()
        if ty is None:
            for arg in function.args:
                if arg.get("name", None) == phi.dest:
                    ty = arg["type"]
                    break

        assert ty
        return ty

    def to_bril() -> typing.Generator[Instruction, None, None]:
        for bb in cfg.blocks.values():
            for instr in bb.instructions:
                if isinstance(instr, PhiFunction):
                    instr.type = bfs_find_type(instr, cfg)
        for bb in cfg.blocks.values():
            for instr in bb.instructions:
                if isinstance(instr, PhiFunction):
                    eprint("yielded phi")
                    yield ValueOperation(
                        {
                            "op": "phi",
                            "dest": ssa_name(cast(Ssa, instr.dest)),
                            "type": instr.type,
                            "args": [ssa_name(cast(Ssa, arg)) for arg in instr.args],
                            "labels": instr.labels,
                        }
                    )
                elif isinstance(instr, ValueOperation):
                    instr.args = [ssa_name(arg) for arg in instr.args]
                    assert instr.dest
                    instr.dest = ssa_name(instr.dest)
                    yield ValueOperation(instr.to_dict())
                elif isinstance(instr, EffectOperation):
                    instr.args = [ssa_name(arg) for arg in instr.args]
                    yield EffectOperation(instr.to_dict())
                elif isinstance(instr, Const):
                    assert instr.dest
                    instr.dest = ssa_name(instr.dest)
                    yield Const(instr.to_dict())
                elif isinstance(instr, Label):
                    yield instr
                else:
                    raise NotImplementedError

    function.instrs = list(to_bril())
    for arg in function.args:
        if "name" in arg:
            arg["name"] = ssa_name(Ssa(arg["name"]))
