import hashlib
import os
import re

from py4j.java_gateway import GatewayParameters, JavaGateway, launch_gateway

SPECTRA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "Spectra")
JAR = os.path.join(SPECTRA, "target", "runner-jar-with-dependencies.jar")
SNARK_TIME_LIMIT = ["(defparameter *risk-time-limit* 1.0)",
                    "(unless (get 'setup-snark 'risk-original)"
                    "  (setf (get 'setup-snark 'risk-original) (symbol-function 'setup-snark))"
                    "  (setf (symbol-function 'setup-snark)"
                    "        (lambda (&key (time-limit 59) (verbose nil))"
                    "          (funcall (get 'setup-snark 'risk-original)"
                    "                   :time-limit (min time-limit *risk-time-limit*) :verbose verbose))))"]
_jvm = _prover = _heuristic = None
_prove_cache, _plan_cache = {}, {}


def start():
    global _jvm, _prover, _heuristic
    port = launch_gateway(jarpath=JAR, cwd=SPECTRA, die_on_exit=True)
    _jvm = JavaGateway(gateway_parameters=GatewayParameters(port=port, auto_convert=True)).jvm
    _jvm.org.rairlab.shadow.prover.core.SnarkWrapper.getInstance()
    for form in SNARK_TIME_LIMIT:
        _jvm.org.armedbear.lisp.Interpreter.getInstance().eval(form)
    _prover = _jvm.org.rairlab.shadow.prover.Py4JServer()
    invoke, cls = _jvm.java.lang.invoke, _jvm.java.lang.Class.forName
    h = invoke.MethodHandles.publicLookup().findStatic(
        cls("org.rairlab.planner.heuristics.ConstantHeuristic"), "h",
        invoke.MethodType.fromMethodDescriptorString("(Lorg/rairlab/planner/State;)I",
                                                     _jvm.java.lang.ClassLoader.getSystemClassLoader()))
    _heuristic = invoke.MethodHandleProxies.asInterfaceInstance(cls("java.util.function.Function"), h)


def prove(assumptions, goal):
    key = (tuple(sorted(assumptions)), goal)
    if key not in _prove_cache:
        if _jvm is None:
            start()
        out = _prover.prove(list(assumptions), goal)
        if out and (out.startswith("Error") or "ParsingException" in out or "Could not parse" in out):
            raise ValueError(f"ShadowProver could not parse:\n{out}\ngoal: {goal}")
        if out in (None, "FAILED"):
            return None
        _prove_cache[key] = out
    return _prove_cache[key]


def plan(description, max_depth):
    key = hashlib.sha1(f"{description}|{max_depth}".encode()).hexdigest()
    if key not in _plan_cache:
        if _jvm is None:
            start()
        problem = _jvm.org.rairlab.planner.utils.PlanningProblem.readFromString(description).get(0)
        planner = _jvm.org.rairlab.planner.search.AStarPlanner()
        planner.setK(1)
        if max_depth > 0:
            planner.setMaxDepth(max_depth)
        plans = planner.plan(problem.getBackground(), problem.getActions(), problem.getStart(), problem.getGoal(),
                             _heuristic)
        _plan_cache[key] = [tuple(step.split()) for step in re.findall(
            r"\(([^()]*)\)", plans.toArray()[0].getActions().toString())] if plans.size() else None
    return _plan_cache[key]
