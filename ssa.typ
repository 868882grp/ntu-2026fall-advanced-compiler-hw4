#set text(size: 13pt, font: ((name: "Libertinus Serif", covers: "latin-in-cjk"), "Noto Serif CJK JP"))

#show math.sum: math.limits
#show math.product: math.limits
#show math.xor: math.limits
#show math.xor.big: math.limits
#show math.union: math.limits
#show math.union.big: math.limits
#show math.inter: math.limits
#show math.inter.big: math.limits
#show math.integral: math.limits
#show link: set text(fill: blue)
#set quote(block: true)

#import "@preview/commute:0.3.0": arr, commutative-diagram, node

#let skip_vector_marker = (
  sym.dots,
  sym.dots.h,
  sym.dots.h.c,
  sym.dots.v,
  sym.dots.up,
  sym.dots.down,
)
#let hl(content) = box(
  content,
  inset: 0.1em,
  radius: 0.2em,
  fill: gradient.linear(
    rgb("#F5AAAA"), // Soft coral red
    rgb("#FFD0A6"), // Peach orange
    rgb("#FFF0B3"), // Warm pastel yellow
    angle: 33deg,
  ),
)
#let quo(expr) = {
  set math.frac(style: "skewed")
  expr
}
#let row(expr) = {
  $cancel(#h(1em) expr #h(1em), angle: #90deg, stroke: #(dash: "dashed", paint: black.transparentize(67%)))$
}
#let col(expr) = {
  $cancel(#v(1em) expr #v(1em), angle: #0deg, stroke: #(dash: "dashed", paint: black.transparentize(67%)))$
}
#let rows(..exprs) = {
  let arr = exprs.pos().map(expr => if expr in skip_vector_marker [ #expr ] else [#row(expr)])
  math.vec(..arr)
}
#let cols(..exprs) = {
  let arr = exprs.pos().map(expr => if expr in skip_vector_marker [ #expr ] else [#col(expr)])
  math.mat(..arr)
}

#let aut = $op("Aut")$
#let endo = $op("End")$
#let ann = $op("Ann")$
#let hom = $op("Hom")$
#let subgroup = $subset.eq^"group"$
#let subideal = $subset.eq^"ideal"$
#let submodule = $subset.eq^"module"$
#let subring = $subset.eq^"ring"$
#let inj = $arrow.r.hook$
#let surj = $arrow.r.twohead$
#let iso = $arrow.r.tilde$
#let where = $mid(|)$
#let diag = $op("diag")$

#let ind = $bb(1)$
#let plr = $op("LR")$
#let pllr = $op("LLR")$
#let lrt = $"LRT"$
#let pr = $op("Pr")$
#let given = $mid(|)$
#let vs = $mid(bar.v.double)$

#let dom = $op("Dom")$
#let idom = $op("IDom")$
#let ee = $cal(e)$
#let pp = $cal(p)$

EaC considers $phi$-functions to be _assignments_ that happen _concurrently_, which assigns the value according to the exact control flow via which the BB was entered

Concurrency is not exactly clear, like, WTH?

Assignment is ackchyually rather reasonable: this reflects in the $phi$ insertion algorithm:

```
for each name x in Globals:
    worklist <- blocks[x]
    for each block bb in worklist:
        for each df in dominance_frontier[block]:
            if df has no phi for name x:
                insert phi for x in df
                worklist <- worklist union {d}
```

Each assignment to same name in original code shall correspond to a new $phi$ in it _dominance frontier_: that's the BB where this assignment might be "ambiguous". And so if we do just that, this is also an _assignment_, and so we should look further dominance frontier.

A block may be dominance frontier of multiple blocks, thus its instructions might be scanned multiple times to search for $phi$ for different variable names. We could instead maintain a list of blocks to which we've added $phi$ for certain (variable) name.

== Dominance

Lattice theory, iterative update: $ dom(n) = {n} union (inter.big_(p in op("preds")(n)) dom(p)) $

$idom(n)$: nearest dominator of $n$, except $n$ itself (so might not exist)

Dominance is "ordered": if ${x, y} subset.eq dom(nu)$, then for all path $pp(gamma, nu)$ (root $gamma$) we know $x in pp(gamma, nu) and y in pp(gamma, nu)$. If there are paths $pp_x$ and $pp_y$ in which $x$ is closer to $nu$ than $y$ and vice versa in $pp_y$, so $ pp_x & = {gamma, w_1, dots, w_i = y, dots, w_j = x, dots, nu} \
pp_y & = {gamma, z_1, dots, z_k = x, dots, z_l = y, dots, nu} $ but then we'd have $pp^prime := {gamma, w_1, dots, w_i = y = z_l, z_(l+1), dots, nu}$ containing no $x$ (paths are vertices disjoint), meaning $x in.not dom(nu)$. So either $y$ is always closer than $x$ or the opposite.

Uniqueness of $idom$: an immediate application of ordered-ness of $dom$. In particular $dom(nu)$ could be enumerated by iterating $idom$.

Lemma: if $x -> y -> nu$ and $x in dom(nu)$, then $x in dom(y)$

Proof: $dom$ is a $forall$ property; if there's a path from root $gamma$ to $y$, denoted as $pp(gamma, y)$, then by $x -> y -> nu$ we know we could adjoin $pp(gamma, y)$ with $ee(y, nu)$ to get $pp(gamma, nu)$, in particular $x in pp(gamma, nu)$ by $x in dom(y)$ premise. But we adjoined only edge $ee(y, nu)$. And so $x in pp(gamma, y)$.

Let our node be $nu$, root $gamma$, and the following algorithm for finding dominance frontier:

```
for all nodes n in the cfg
    df(n) ← {}
for all nodes n, in the cfg
    if n has multiple predecessors:
        for each predecessor p of n
        runner ← p
        while runner != IDom(n)
            df(runner) ← df(runner) union {n}
            runner ← IDom(runner)
```

== $phi$ Insertion

So if a global (i.e. upper exposed usage) variable $g$ is defined in block $beta$, we should insert $phi$ at its _dominance frontiers_. But what classifies as dominance frontier anyway?

There are two cases: either there is some _cycle_, i.e. sequence of vertices disjoint except exactly first and last, of basic blocks that contains $beta$, or $beta$ is not in any cycle. In the latter case the usual "dominance frontier is those out of dominance region" works just fine, so let's see what happens to the former case.

Say $beta$ is in some _cycle_. This wrecks hazard! If $g$ were defined earlier, say function argument or some predecessor, then $beta$ is itself also a place that requires $phi$ for $g$ if it reads from $g$.

I believe that's all: $phi$ is required only for global variable modifications, and for each such block like $beta$ either there's no cycle or there is cycle. And in those cycles, nodes are exactly one of $3$ possibilities: it's $beta$ itself, it's _strictly dominated_ by $beta$, or it's not dominated by $beta$. The latter two cases shall be clear. And we just argued the first probability needs $phi$.

- Why stop at $idom(nu)$?
  - Here we're seeing if $nu$ is dominance frontier of any node. So those $dom(nu) without idom(nu)$ need not worry: dominance frontier is blocks _outside_ of your dominated nodes.
  - If $x in.not dom(nu)$...
    - By definition if $nu$ is in dominance frontier of $x$ means some path $pp = pp(x, nu) = {x, dots, y, nu}$ s.t. $x in dom(y)$
    - By immediate dominance of $nu$, either $pp = {x, dots, idom(nu), dots, y, nu}$ or $pp^prime = {idom(nu), dots, x, dots, y, nu}$
    - $pp = {x, dots, idom(nu), dots, y, nu} and x in dom(y)$, by lemma we have $x in dom(idom(nu))$, meaning $x in dom(nu)$, $bot$
    - $pp^prime = {idom(nu), dots, x, dots, y, nu} and x in dom(y)$, by uniqueness of $idom$, $x$ would be finite times of $idom$ iterations starting from $y$, meaning $nu$ is indeed put into dominance frontier of $x$ after some finite iterations in the algorithm

== Implementation Details

This homework asks only for SSA, in particular the #link("https://capra.cs.cornell.edu/bril/lang/ssa.html")[old-fashioned] way of `phi` Bril instruction: we cannot "push $phi$ upwards" for the judge `is_ssa.py` simply rejects it. Such implementation works, but whether or not to use `phi` is not explicitly mentioned, though.

Again note that $phi$ is _not_ a real instruction: it reads the control flow, which most real world machines don't implement. In our case, though, `brili` does read control flow and handles `phi` - provided you label the inputs properly. In particular you probably need to label all the anonymous blocks if they were to define some "global" variables.

A "pseudo entry" is inserted right at function beginning, of which predecessor is empty and successor is our original first entry block: the first basic block shall be deemed as having at least one predecessor, that is, the function arguments or the caller. In particular such check helps when deciding where to place $phi$: if any block were to jump to function entry, then it's a place of joining control flows!

