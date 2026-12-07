package rise.elevate

import elevate.core.strategies.basic._
import elevate.core.strategies.traversal._
import elevate.core.{RewriteResult, Strategy}
import rise.core.DSL.Type._
import rise.core.DSL._
import rise.core.primitives._
import rise.core._
import rise.core.types.{NatKind, _}
import rise.core.types.DataType._
import rise.elevate.rules._
import rise.elevate.rules.algorithmic._
import rise.elevate.rules.traversal._
import rise.elevate.rules.traversal.default._
import rise.elevate.strategies.traversal._
import rise.elevate.util._
import _root_.util.gen

import scala.collection.immutable
import scala.language.implicitConversions

class tilingPrint extends test_util.Tests {

  val BENF = rise.elevate.strategies.normalForm.BENF()(default.RiseTraversable)
  val DFNF = rise.elevate.strategies.normalForm.DFNF()(default.RiseTraversable)
  val CNF = rise.elevate.strategies.normalForm.CNF()(default.RiseTraversable)
  val RNF = rise.elevate.strategies.normalForm.RNF()(default.RiseTraversable)

  def tileND = rise.elevate.strategies.tiling.tileND(default.RiseTraversable)
  def tileNDList = rise.elevate.strategies.tiling.tileNDList(default.RiseTraversable)

  implicit def rewriteResultToExpr(r: RewriteResult[Expr]): Expr = r.get

  def betaEtaEquals(a: Rise, b: Rise): Boolean = {
    val na = BENF(a).get
    val nb = BENF(b).get
    val uab: Rise = toBeTyped(na) !: nb.t
    makeClosed(uab) =~~= makeClosed(nb)
  }

  def assertTiled(label: String, input: Rise, strat: Strategy[Rise], expected: Rise): Unit = {
    val actual: Rise = strat(input)
    println(s"=== $label ===")
    println(s"Input:\n${BENF(input).get}")
    println(s"Output:\n${BENF(actual).get}\n")
    assert(betaEtaEquals(actual, expected))
  }
  // Check that DSL makes sense

  test("DFNF") {
    assert(betaEtaEquals(
      λ(i => λ(f => *(f) $ i)),
      λ(i => λ(f => *!(f) $ i))
    ))

    assert(betaEtaEquals(
      DFNF(λ(i => λ(f => **(f) $ i))),
      λ(i => λ(f => **!(f) $ i))
    ))

    assert(betaEtaEquals(
      DFNF(λ(i => λ(f => ***(f) $ i))),
      λ(i => λ(f => ***!(f) $ i))
    ))
  }

  // Tiling one loop

  test("tileND - tile one loop 1D") {
    logger.debug(body(body(tileND(1)(tileSize)) `;` BENF)(λ(i => λ(f => *(f) $ i))).toString)
    logger.debug(λ(i => λ(f => (J o **(f) o S) $ i)).toString)
    assertTiled("tile one loop 1D",
      λ(i => λ(f => *(f) $ i)),
      body(body(tileND(1)(tileSize))),
      λ(i => λ(f => (J o **(f) o S) $ i))
    )
  }

  test("tileND - tile one loop 2D") {
    val input2D = λ(i => λ(f => **!(f) $ i))

    // outer
    assertTiled("tile one loop 2D (outer)",
      input2D,
      body(body(tileND(1)(tileSize))),
      λ(i => λ(f => (J o ***(f) o S) $ i))
    )

    // inner
    assertTiled("tile one loop 2D (inner)",
      input2D,
      body(body(fmap(tileND(1)(tileSize)))),
      λ(i => λ(f => *(J o **(f) o S) $ i))
    )
  }

  test("tileND - tile one loop 3D") {
    val input3D = λ(i => λ(f => ***!(f) $ i))

    // outer
    assertTiled("tile one loop 3D (outer)",
      input3D,
      body(body(tileND(1)(tileSize))),
      λ(i => λ(f => (J o ****(f) o S) $ i))
    )

    // middle
    assertTiled("tile one loop 3D (middle)",
      input3D,
      body(body(fmap(tileND(1)(tileSize)))),
      λ(i => λ(f => *(J o ***(f) o S) $ i))
    )

    // inner
    assertTiled("tile one loop 3D (inner)",
      input3D,
      body(body(fmap(fmap(tileND(1)(tileSize))))),
      λ(i => λ(f => **(J o **(f) o S) $ i))
    )
  }

  test("tileND - tile one loop 4D") {
    // dimensions: M.N.O.P (inner->outer)
    val input4D = λ(i => λ(f => ****!(f) $ i))

    // P
    assertTiled("tile one loop 4D (P)",
      input4D,
      body(body(tileND(1)(tileSize))),
      λ(i => λ(f => (J o *****(f) o S) $ i))
    )

    // O
    assertTiled("tile one loop 4D (O)",
      input4D,
      body(body(fmap(tileND(1)(tileSize)))),
      λ(i => λ(f => *(J o ****(f) o S) $ i))
    )

    // N
    assertTiled("tile one loop 4D (N)",
      input4D,
      body(body(fmap(fmap(tileND(1)(tileSize))))),
      λ(i => λ(f => **(J o ***(f) o S) $ i))
    )

    // M
    assertTiled("tile one loop 4D (M)",
      input4D,
      body(body(fmap(fmap(fmap(tileND(1)(tileSize)))))),
      λ(i => λ(f => ***(J o **(f) o S) $ i))
    )
  }

  // Tiling two loops

  test("tileND - tile two loops 2D") {
    assertTiled("tile two loops 2D",
      λ(i => λ(f => **!(f) $ i)),
      body(body(tileND(2)(tileSize))),
      λ(i => λ(f => (J o **(J) o *(T) o ****(f) o *(T) o **(S) o S) $ i))
    )
  }

  test("tileND - tile two loops 3D") {
    val input3D = λ(i => λ(f => ***!(f) $ i))

    // outer two
    assertTiled("tile two loops 3D (outer)",
      input3D,
      body(body(tileND(2)(tileSize))),
      DFNF(λ(i => λ(f => (J o **(J) o *(T) o *****(f) o *(T) o **(S) o S) $ i)))
    )

    // inner two
    assertTiled("tile two loops 3D (inner)",
      input3D,
      body(body(fmap(tileND(2)(tileSize)))),
      DFNF(λ(i => λ(f => *(J o **(J) o *(T) o ****(f) o *(T) o **(S) o S) $ i)))
    )
  }

  test("tileND - tile two loops 4D") {
    val input4D = λ(i => λ(f => ****!(f) $ i))

    // outer two
    assertTiled("tile two loops 4D (outer)",
      input4D,
      body(body(tileND(2)(tileSize))),
      λ(i => λ(f => (J o **(J) o *(T) o ******(f) o *(T) o **(S) o S) $ i))
    )

    // middle two
    assertTiled("tile two loops 4D (middle)",
      input4D,
      body(body(fmap(tileND(2)(tileSize)))),
      λ(i => λ(f => *(J o **(J) o *(T) o *****(f) o *(T) o **(S) o S) $ i))
    )

    // inner two
    assertTiled("tile two loops 4D (inner)",
      input4D,
      body(body(fmap(fmap(tileND(2)(tileSize))))),
      λ(i => λ(f => **(J o **(J) o *(T) o ****(f) o *(T) o **(S) o S) $ i))
    )
  }

  // Tiling three loops

  test("tileND - tile three loops 3D") {
    assertTiled("tile three loops 3D",
      λ(i => λ(f => ***!(f) $ i)),
      body(body(tileND(3)(tileSize))),
      λ(i => λ(f => (
      J o **(J) o ****(J) o
      ***(T) o *(T) o **(T) o
      ******(f) o
      **(T) o *(T) o ***(T) o
      ****(S) o **(S) o S) $ i))
    )
  }

  test("tileND - tile three loops 4D") {
    val input4D = λ(i => λ(f => ****!(f) $ i))

    // outer three
    assertTiled("tile three loops 4D (outer)",
      input4D,
      body(body(tileND(3)(tileSize))),
      λ(i => λ(f => (
      J o **(J) o ****(J) o
      ***(T) o *(T) o **(T) o
      *(******(f)) o
      **(T) o *(T) o ***(T) o
      ****(S) o **(S) o S) $ i))
    )

    // inner three
    assertTiled("tile three loops 4D (inner)",
      input4D,
      body(body(fmap(tileND(3)(tileSize)))),
      λ(i => λ(f => *(
      J o **(J) o ****(J) o
      ***(T) o *(T) o **(T) o
      ******(f) o
      **(T) o *(T) o ***(T) o
      ****(S) o **(S) o S) $ i))
    )
  }

  // Tiling four loops

  test("tileND - tile four loops 4D") {
    val input4D: Rise = λ(i => λ(f => ****!(f) $ i))
    val gold: Rise = λ(i => λ(f => (
      J o **(J) o ****(J) o ******(J) o
        *****(T) o ***(T) o ****(T) o *(T) o **(T) o ***(T) o
        ****(****(f)) o
        ***(T) o **(T) o *(T) o ****(T) o ***(T) o *****(T) o
        ******(S) o ****(S) o **(S) o S) $ i
      ))

    assertTiled("tile four loops 4D",
      input4D,
      body(body(tileND(4)(tileSize))),
      gold
    )
  }

  // Codegen tests

  def inputT(dim: Int, n : List[Nat]): ArrayType = dim match {
    case 1 => ArrayType(n.head, f32)
    case d => ArrayType(n.head, inputT(d-1, n.tail))
  }

  def wrapInLambda[T <: Expr](dim: Int,
                              f: ToBeTyped[Identifier] => ToBeTyped[T],
                              genInputType: List[Nat] => ArrayType,
                              natIds: List[Nat] = List()): ToBeTyped[DepLambda[Nat, NatIdentifier]] = {
    dim match {
      case 1 => depFun((n: Nat) => fun(genInputType( natIds :+ n))(f))
      case d => depFun((n: Nat) => wrapInLambda(d - 1, f, genInputType, natIds :+ n))
    }
  }

  // todo: this should use mapSeqCompute and CNF instead of RNF
  // ... but mapAcceptorTranslation for split is missing
  val lower: Strategy[Rise] = DFNF `;` CNF `;` normalize.apply(lowering.mapSeq) `;` BENF

  val identity = depFun((t: DataType) => foreignFun("identity", immutable.Seq("y"), "{ return y; }", t ->: t))
  val floatId: Expr = identity(f32)

  test("codegen 1D tiles") {
    val highLevel = wrapInLambda(1, i => *(floatId) $ i, inputT(1, _)).toExpr
    val tiled = one(body(tileND(1)(tileSize))).apply(highLevel).get

    logger.debug(gen.c.function.asStringFromExpr(lower(highLevel)))
    logger.debug(gen.c.function.asStringFromExpr(lower(tiled)))
  }

  //TODO make this work without implicit array assignments
  ignore("codegen 2D tiles") {
    val highLevel = wrapInLambda(2, i => **!(floatId) $ i, inputT(2, _))
    val tiled = one(one(body(tileND(2)(tileSize)))).apply(highLevel).get

    logger.debug(gen.c.function.asStringFromExpr(lower(highLevel)))
    logger.debug(gen.c.function.asStringFromExpr(lower(tiled)))
  }

  //TODO make this work without implicit array assignments
  ignore("codegen 3D tiles") {
    val highLevel = wrapInLambda(3, i => ***!(floatId) $ i, inputT(3, _))
    val tiled = one(one(one(body(tileNDList(List(4,8,16)))))).apply(highLevel).get

    logger.debug(gen.c.function.asStringFromExpr(lower(highLevel)))
    logger.debug(gen.c.function.asStringFromExpr(lower(tiled)))
  }

  //TODO make this work without implicit array assignments
  ignore("codegen two innermost of three loops") {
    val highLevel = wrapInLambda(3, i => ***!(floatId) $ i, inputT(3, _))
    val tiled = one(one(one(body(fmap(tileND(2)(tileSize)))))).apply(highLevel).get


    logger.debug(gen.c.function.asStringFromExpr(lower(highLevel)))
    logger.debug(gen.c.function.asStringFromExpr(lower(tiled)))
  }

 // Tests related to fixing some development issues

  test("map fission issue when used with zip") {
    def xsT(N : Nat) = ArrayType(N, f32)
    def ysT(N : Nat) = ArrayType(N, f32)

    val mulT = fun(x => fst(x) * snd(x))

    val simple = depFun((n: Nat) => fun(xsT(n))(xs => fun(ysT(n))(ys =>
        zip(xs)(ys) |> map(mulT)
    ))).toExpr

    // we can't fission the map
    assert(betaEtaEquals(RNF(simple), simple))
    // and tiling it doesn't break it either
    (topDown(splitJoin(4)) `;` RNF `;` DFNF)(simple)
    (topDown(tileND(1)(4)) `;` RNF `;` DFNF)(simple)
  }

  test("normalform actually normalizes") {
    val gold = λ(i => λ(f => (J o **(f) o S) $ i))
    assert(betaEtaEquals((RNF `;` BENF) (λ(i => λ(f => (J o **(f) o S) $ i))), gold))
    assert(betaEtaEquals((RNF `;` RNF `;` BENF) (λ(i => λ(f => (J o **(f) o S) $ i))), gold))
    assert(betaEtaEquals((RNF `;` RNF `;` RNF `;` BENF) (λ(i => λ(f => (J o **(f) o S) $ i))), gold))

    val gold2 = DFNF(λ(i => λ(f => (J o **(f) o S) $ i))).get
    assert(makeClosed((DFNF `;` DFNF)(λ(i => λ(f => (J o **(f) o S) $ i))).get) =~= makeClosed(gold2))
    assert(makeClosed((DFNF `;` DFNF `;` DFNF)(λ(i => λ(f => (J o **(f) o S) $ i))).get) =~= makeClosed(gold2))

    val gold3 = (DFNF `;` RNF)(λ(i => λ(f => (J o **(f) o S) $ i))).get
    assert(makeClosed((DFNF `;` RNF `;` DFNF `;` RNF)(λ(i => λ(f => (J o **(f) o S) $ i))).get) =~= makeClosed(gold3))
  }

  // for dull comparison TODO

  def isSuccess(r: RewriteResult[Rise]): Boolean = r match {
    case elevate.core.Success(_) => true
    case elevate.core.Failure(_) => false
  }

  test("Experiment A: Input Brittleness") {
    println("Experiment A: Input Brittleness")

    val strat = body(body(tileND(2)(tileSize)))

    // Baseline 2D program (unperturbed)
    val baseline2D = λ(i => λ(f => **!(f) $ i))
    val baselineRes: RewriteResult[Rise] = strat(baseline2D)
    println(s"Baseline 2D:")
    println(s"   Input:   ${BENF(baseline2D).get}")
    println(s"   Success: ${isSuccess(baselineRes)}")
    assert(isSuccess(baselineRes))

    // Perturbation 1: Redundant unreduced beta-redex ((λx. **!(f) $ x) $ i)
    // Semantically identical to baseline2D, but introduces a lambda application
    val perturbedBeta = λ(i => λ(f => (λ(x => **!(f) $ x)) $ i))
    val betaRes: RewriteResult[Rise] = strat(perturbedBeta)
    println(s"\nPerturbation 1 (Unreduced Beta-Redex):")
    println(s"   Input:   ${perturbedBeta}")
    println(s"   Success: ${isSuccess(betaRes)}")
    println(s"   Result:  ${betaRes}")
    assert(!isSuccess(betaRes), "elevate should fail because navigation hits a lambda abstraction instead of map")

    // Perturbation 2: Identity mapping composition (**!(f) o *(id)) $ i
    // Semantically identical to **!(f) $ i because *(id) is identity on arrays
    val idFun = λ(x => x)
    val perturbedId = λ(i => λ(f => (**!(f) o *(idFun)) $ i))
    val idRes: RewriteResult[Rise] = strat(perturbedId)
    println(s"\nPerturbation 2 (Identity Map Composition):")
    println(s"   Input:   ${perturbedId}")
    println(s"   Success: ${isSuccess(idRes)}")
    println(s"   Result:  ${idRes}")
    assert(!isSuccess(idRes), "eleavte should fail because top-level is a composition rather than a map")

    // Perturbation 3: Explicit Eta-expanded Lambda inside map
    val perturbedEta = λ(i => λ(f => map(λ(row => map(λ(x => f $ x)) $ row)) $ i))
    val etaRes: RewriteResult[Rise] = strat(perturbedEta)
    println(s"\nPerturbation 3 (Eta-expanded inner lambdas):")
    println(s"   Input:   ${perturbedEta}")
    println(s"   Success: ${isSuccess(etaRes)}")
    println(s"   Result:  ${etaRes}")

    println("\n>>> Conclusion for Experiment A:")
    println(">>> elevate strategies assume exact syntactic AST patterns at fixed navigation offsets.")
    println(">>> Minor semantic-preserving perturbations break the rewrite pipeline.\n")
  }

  test("Experiment B: Phase Ordering (Tiling vs. Map Fusion)") {
    println("Experiment B: Phase Ordering (Tiling vs. Fusion)")

    // two consecutive array transformations: map(f) >> map(g)
    val pipeline = λ(i => λ(f => λ(g => (map(f) >> map(g)) $ i)))
    println(s"Initial pipeline:\n${pipeline}\n")

    // Order 1: first Fuse, then Tile
    val order1Strategy = topDown(mapFusion) `;` topDown(tileND(1)(tileSize))
    val order1Res: RewriteResult[Rise] = order1Strategy(pipeline)
    println(s"Order 1: Fuse then Tile")
    println(s"Success: ${isSuccess(order1Res)}")
    assert(isSuccess(order1Res))
    println(s"Resulting Program (Fused AND Tiled into 1 loop nest):")
    println(s"${BENF(order1Res.get).get}\n")

    // Order 2: First Tile, then try to Fuse
    val tileStage = topDown(tileND(1)(tileSize))
    val tiledFirst: RewriteResult[Rise] = tileStage(pipeline)
    println(s"Order 2: Tile then Fuse")
    println(s"Step 2a (Tile First): Success = ${isSuccess(tiledFirst)}")
    assert(isSuccess(tiledFirst))
    println(s"Intermediate AST after Tiling:\n${BENF(tiledFirst.get).get}\n")

    val order2Strategy = topDown(tileND(1)(tileSize)) `;` topDown(mapFusion)
    val order2Res: RewriteResult[Rise] = order2Strategy(pipeline)
    println(s"Step 2b (Try Map Fusion after Tiling):")
    println(s"Success: ${isSuccess(order2Res)}")
    println(s"Result:  ${order2Res}")
    assert(!isSuccess(order2Res), "Map fusion must fail because join/split structure blocks the mapFusion pattern!")

    println("\n>>> Conclusion for Experiment B:")
    println(">>> In elevate, applying Tiling first destroys the ability to fuse maps.")
    println(">>> The pipeline is strictly order-dependent (phase-ordering problem).")
    println(">>> In an e-graph, both representations coexist, resolving the phase order.\n")
  }
}
