package rise.elevate

import rise.core.DSL._
import rise.core._
import rise.core.primitives._
import rise.core.types._
import rise.elevate.rules.traversal._
import rise.elevate.rules.traversal.default._

// Run Elevate's tileND on one example and print the result in Dull's notation.
//   TILE=2,2 DIMS=2 sbt "testOnly rise.elevate.dullTry"
// is the Elevate counterpart of (TileND (ListElem 2 (ListElem 2 Empty)) (Map (Map f))).
class dullTry extends test_util.Tests {
  implicit val ev: elevate.core.strategies.Traversable[Rise] = default.RiseTraversable

  val sizes: List[Int] = sys.env.getOrElse("TILE", "2,2").split(",").map(_.trim.toInt).toList
  val dims: Int = sys.env.getOrElse("DIMS", sizes.size.toString).toInt

  def nest(d: Int, f: ToBeTyped[Rise]): ToBeTyped[Rise] =
    if (d == 0) f else { val x = identifier(freshName("e")); map(lambda(x, app(nest(d - 1, f), x))) }

  def stage(e: Expr): String = e match {
    case join() => "J"
    case transpose() => "T"
    case DepApp(NatKind, split(), n: Nat) => s"(Split $n)"
    case App(map(), g) => s"(Map ${stage(g)})"
    case Lambda(x, App(g, y)) if x == y => stage(g)
    case Identifier(_) => "f"
    case other => s"<?$other>"
  }

  def stages(e: Expr): List[String] = e match {
    case App(g, Identifier(_)) => List(stage(g))
    case App(g, rest) => stage(g) :: stages(rest)
    case other => List(s"<?$other>")
  }

  // Elevate's own notation, as in its tests (tiling.scala): *(g) = map g, o = composition
  def stageE(e: Expr): String = e match {
    case join() => "J"
    case transpose() => "T"
    case DepApp(NatKind, split(), n: Nat) => s"split($n)"
    case App(map(), g) =>
      val inner = stageE(g)
      if (inner.startsWith("*")) "*" + inner else s"*($inner)"
    case Lambda(x, App(g, y)) if x == y => stageE(g)
    case Identifier(_) => "f"
    case other => s"<?$other>"
  }

  def stagesE(e: Expr): List[String] = e match {
    case App(g, Identifier(_)) => List(stageE(g))
    case App(g, rest) => stageE(g) :: stagesE(rest)
    case other => List(s"<?$other>")
  }

  def inElevate(e: Expr): String = e match {
    case Lambda(_, b) => inElevate(b)
    case body => stagesE(body).mkString(" o ")
  }

  def dull(e: Expr): String = e match {
    case Lambda(_, b) => dull(b)
    case body => stages(body).reduceRight((s, rest) => s"(O $s $rest)")
  }

  test("tileND example") {
    val input: Rise = fun(i => fun(f => nest(dims, f) $ i))
    val dullInput = s"(TileND ${sizes.foldRight("Empty")((k, r) => s"(ListElem $k $r)")} " +
      (1 to dims).foldRight("f")((_, r) => s"(Map $r)") + ")"
    val result = body(body(rise.elevate.strategies.tiling.tileNDList(ev)(sizes)))(input)
    val out = rise.elevate.strategies.normalForm.BENF()(ev)(result.get).get
    val elevateInput = s"tileNDList(List(${sizes.mkString(", ")})) on " + ("*" * dims) + "(f)"
    println(s"ELEVATE input (Dull notation): $dullInput")
    println(s"ELEVATE input (Elevate notation): $elevateInput")
    println(s"ELEVATE output (Dull notation): ${dull(out)}")
    println(s"ELEVATE output (Elevate notation): ${inElevate(out)}")
  }
}
