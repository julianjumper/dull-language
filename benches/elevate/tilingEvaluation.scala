package rise.elevate

import elevate.core.Strategy
import elevate.core.strategies.basic._
import rise.core.DSL._
import rise.core._
import rise.core.primitives._
import rise.core.types._
import rise.core.types.DataType.ArrayType
import rise.elevate.rules._
import rise.elevate.rules.algorithmic._
import rise.elevate.rules.traversal._
import rise.elevate.rules.traversal.default._
import rise.elevate.strategies.normalForm._
import rise.elevate.strategies.traversal._
import elevate.core.Success
import elevate.core.Failure
import elevate.core.strategies.predicate._
import elevate.macros.RuleMacro.rule
import rise.elevate.strategies.predicate._

// elevate side of the loop tiling case study, run by scripts/eval_tiling.py elevate
// eval_tiling.py copies this file into shine at src/test/scala/rise/elevate/
//   part 1, test "test cases":          the 10 test cases of elevate, prints CASE lines
//   part 2, test "robustness variants": the robustness variants, prints ROBUST lines
//   ROBUST_DIMS=2,3 TILE=32 sbt "testOnly rise.elevate.tilingEvaluation"
class tilingEvaluation extends test_util.Tests {
  implicit val ev: elevate.core.strategies.Traversable[Rise] = default.RiseTraversable

  val tile: Int = sys.env.getOrElse("TILE", "32").toInt
  val dimsList: List[Int] = sys.env.getOrElse("ROBUST_DIMS", "2,3").split(",").map(_.trim.toInt).toList
  val warmup = 5
  val measured = 20

  // shared by both parts

  def nest(d: Int, f: ToBeTyped[Rise]): ToBeTyped[Rise] =
    if (d == 0) f else { val x = identifier(freshName("e")); map(lambda(x, app(nest(d - 1, f), x))) }

  def tileNDList(d: Int): Strategy[Rise] = rise.elevate.strategies.tiling.tileNDList(ev)(List.fill(d)(tile))

  // strategy under the lambdas in front of the input
  def underLambdas(lambdas: Int, s: Strategy[Rise]): Strategy[Rise] =
    (1 to lambdas).foldLeft(s)((inner, _) => body(inner))

  // printing in dull notation, names: the lambdas in front are i, f, g
  def stage(e: Expr, names: Map[String, String]): String = e match {
    case join() => "J"
    case transpose() => "T"
    case DepApp(NatKind, split(), n: Nat) => s"(Split $n)"
    case App(map(), g) => s"(Map ${stage(g, names)})"
    case Lambda(x, b) => compose(chain(b, x.name, names))
    case Identifier(n) => names.getOrElse(n, s"<?$n>")
    case other => s"<?$other>"
  }

  def chain(e: Expr, x: String, names: Map[String, String]): List[String] = e match {
    case Identifier(n) if n == x => Nil
    case App(g, rest) => stage(g, names) :: chain(rest, x, names)
    case other => List(s"<?$other>")
  }

  def compose(stages: List[String]): String = stages match {
    case Nil => "Id"
    case _ => stages.reduceRight((s, rest) => s"(O $s $rest)")
  }

  def dull(e: Expr): String = {
    def peel(e: Expr, params: List[String]): (List[String], Expr) = e match {
      case Lambda(x, b) => peel(b, params :+ x.name)
      case b => (params, b)
    }
    val (params, b) = peel(e, Nil)
    val names = params.zip(List("i", "f", "g")).toMap
    compose(chain(b, params.head, names))
  }

  def json(s: String): String = "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n") + "\""

  // cold run, then warm median, as json fields
  def measure(s: Strategy[Rise], input: Rise): List[String] = {
    val begin = System.nanoTime()
    val first = scala.util.Try(s(input))
    val cold = (System.nanoTime() - begin) / 1e6
    val (success, output, error) = first match {
      case scala.util.Success(r) if r.isInstanceOf[elevate.core.Success[_]] =>
        (true, scala.util.Try(dull(BENF()(ev)(r.get).get)).getOrElse("<?print>"), "")
      case scala.util.Success(r) => (false, "", r.toString.take(200))
      case scala.util.Failure(t) => (false, "", t.toString.take(200))
    }
    val warm = if (success) {
      (1 to warmup).foreach(_ => s(input))
      val times = (1 to measured).map { _ =>
        val t = System.nanoTime(); s(input); (System.nanoTime() - t) / 1e6
      }.sorted
      (times(measured / 2 - 1) + times(measured / 2)) / 2
    } else cold
    List(
      s""""success": $success""", s""""output": ${json(output)}""", s""""error": ${json(error)}""",
      s""""time_cold_ms": $cold""", s""""time_warm_median_ms": $warm""",
      s""""warmup": $warmup""", s""""measured": ${if (success) measured else 1}""",
    )
  }

  // part 1: the 10 test cases of elevate
  // tileNDList tiles the outer d loops of a nest of n maps, as in shine's test tiling.scala

  test("test cases") {
    for (d <- 1 to 4; n <- d to 4) {
      val input: Rise = fun(i => fun(f => nest(n, f) $ i))
      val fields = s""""case": ${json(s"tile${d}d_on_${n}d")}""" :: s""""d": $d""" :: s""""dims": $n""" ::
        measure(underLambdas(2, tileNDList(d)), input)
      println("CASE " + fields.mkString("{", ", ", "}"))
    }
  }

  // part 2: robustness variants
  //   mode plain:     tileNDList directly
  //   mode normalise: the four rules dull and egg get, as a normalisation before tileNDList
  //   mode fixed:     normalise, then tileNDListKeepCore, a changed copy of tileNDList

  // (name, number of lambdas in front, input)
  def variants(d: Int): List[(String, Int, Rise)] = List(
    ("base", 2, fun(i => fun(f => nest(d, f) $ i))),
    ("transpose_pair", 2, fun(i => fun(f => transpose(transpose(nest(d, f) $ i))))),
    ("identity_map", 2, fun(i => fun(f => map(fun(x => x)) $ (nest(d, f) $ i)))),
    ("grouping", 2, fun(i => fun(f => fun(x => transpose(transpose(x))) $ (nest(d, f) $ i)))),
    ("fission", 3, fun(i => fun(f => fun(g => nest(d, g) $ (nest(d, f) $ i))))),
  )

  def normalise: Strategy[Rise] =
    normalize(ev)(removeTransposePair <+ mapIdentity <+ betaReduction <+ etaReduction()) `;`
      CNF() `;` DFNF()

  // fix for the fission variant: RNF only fissions a map if the intermediate value is an array,
  // so the fused core stays one stage. the rest is copied from strategies/tiling.scala
  @rule def mapLastFissionArrays: Strategy[Rise] = {
    case e @ App(map(), Lambda(x, App(f, gx)))
      if !contains[Rise](x).apply(f) && !isIdentifier(gx) =>
      gx.t match {
        case _: ArrayType => Success((app(map, lambda(eraseType(x), gx)) >> map(f)) !: e.t)
        case _ => Failure(mapLastFissionArrays)
      }
  }

  def RNFKeepCore: Strategy[Rise] = normalize(ev)(DFNF() `;` mapLastFissionArrays) `;` DFNF()

  def tileNDListKeepCore: List[Int] => Strategy[Rise] =
    n => n.size match {
      case x if x <= 0 => elevate.core.strategies.basic.id
      case 1 => function(splitJoin(n.head))
      case i => fmap(tileNDListKeepCore(n.tail)) `;`
                function(splitJoin(n.head)) `;`
                interchangeKeepCore(i)
    }

  def interchangeKeepCore: Int => Strategy[Rise] =
    d => {
      val joins = d
      val transposes = (1 to d-2).sum
      RNFKeepCore `;` shiftDimRecKeepCore(joins + transposes)(d-1)
    }

  def shiftDimRecKeepCore: Int => Int => Strategy[Rise] =
    position => level => DFNF() `;`
      (level match {
      case 1 => moveTowardsArgument(position)(loopInterchangeAtLevelKeepCore(1))
      case l => shiftDimRecKeepCore(position)(l - 1) `;` RNFKeepCore `;`
        moveTowardsArgument(position + l - 1)(loopInterchangeAtLevelKeepCore(l))
    })

  def loopInterchangeAtLevelKeepCore: Int => Strategy[Rise] =
    level => applyNTimes(level)((e: Strategy[Rise]) => fmap(e))(
      rise.elevate.strategies.tiling.loopInterchange(ev)) `;` RNFKeepCore

  def robustStrategy(mode: String, lambdas: Int, d: Int): Strategy[Rise] = {
    val tiling = if (mode == "fixed") tileNDListKeepCore(List.fill(d)(tile)) else tileNDList(d)
    underLambdas(lambdas, if (mode == "plain") tiling else normalise `;` tiling)
  }

  test("robustness variants") {
    for (d <- dimsList; (name, lambdas, input) <- variants(d); mode <- List("plain", "normalise", "fixed")) {
      val fields = s""""variant": ${json(name)}""" :: s""""dims": $d""" :: s""""mode": ${json(mode)}""" ::
        measure(robustStrategy(mode, lambdas, d), input)
      println("ROBUST " + fields.mkString("{", ", ", "}"))
    }
  }
}
