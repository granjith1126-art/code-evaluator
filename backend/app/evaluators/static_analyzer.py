import ast
import builtins
import difflib
from typing import Any, Dict, List, Optional, Set, Tuple
from app.evaluators.quality import quality_analyzer

_BUILTIN_NAMES: Set[str] = set(dir(builtins)) | {
    "__name__", "__file__", "__doc__", "__package__", "__builtins__"
}


def _get_snippet(lines: List[str], lineno: Optional[int]) -> str:
    if not lineno or lineno < 1 or lineno > len(lines):
        return ""
    return lines[lineno - 1].rstrip()


class _Scope:
    def __init__(self, kind: str, name: str = "<module>"):
        self.kind = kind
        self.name = name
        self.defined: Dict[str, int] = {}  # name -> first lineno
        self.imports: Dict[str, int] = {}  # name -> lineno
        self.used: List[Tuple[str, int]] = []  # (name, lineno)
        self.globals_declared: Set[str] = set()
        self.nonlocals_declared: Set[str] = set()
        self.loop_targets: Dict[str, Tuple[int, Optional[str]]] = {}  # target -> (for_lineno, iter_name)
        self.in_loop_stack: List[Set[str]] = []


class PythonStaticAnalyzer:
    """
    Deterministic AST and scope-based Python static analyzer.
    Classifies findings strictly into:
    - confirmed_error
    - warning
    - potential_issue
    - improvement_suggestion
    """

    def analyze(self, code: str) -> Dict[str, Any]:
        lines = code.splitlines()
        findings: List[Dict[str, Any]] = []

        # 1. Syntax & Indentation Parsing
        try:
            tree = ast.parse(code, filename="<submission>")
        except IndentationError as ie:
            lineno = ie.lineno or 1
            findings.append({
                "title": "Indentation Error",
                "severity": "confirmed_error",
                "category": "IndentationError",
                "line_number": lineno,
                "code_snippet": _get_snippet(lines, lineno),
                "explanation": f"Invalid indentation at line {lineno}: {ie.msg}.",
                "why_it_happens": "Python uses consistent leading whitespace to define code blocks; mismatched spaces, tabs, or unexpected indents prevent parsing.",
                "recommended_correction": "Align indentation consistently using 4 spaces per block level.",
            })
            return self._build_result(
                syntax_valid=False,
                syntax_error=f"IndentationError (line {lineno}): {ie.msg}",
                findings=findings,
                quality_info=quality_analyzer.analyze(code),
            )
        except SyntaxError as se:
            lineno = se.lineno or 1
            findings.append({
                "title": "Python Syntax Error",
                "severity": "confirmed_error",
                "category": "SyntaxError",
                "line_number": lineno,
                "code_snippet": _get_snippet(lines, lineno),
                "explanation": f"Syntax error at line {lineno}, column {se.offset or 1}: {se.msg}.",
                "why_it_happens": "The Python parser encountered invalid syntax such as a missing colon, unclosed bracket/quote, or malformed statement.",
                "recommended_correction": "Inspect the highlighted line and preceding line for missing colons, unmatched parentheses/brackets, or typos.",
            })
            return self._build_result(
                syntax_valid=False,
                syntax_error=f"SyntaxError (line {lineno}): {se.msg}",
                findings=findings,
                quality_info=quality_analyzer.analyze(code),
            )

        # 2. Scope-aware AST Analysis
        self._analyze_ast(tree, lines, findings)

        # 3. Code Quality Metrics via existing AST quality analyzer
        quality_info = quality_analyzer.analyze(code)
        for fb in quality_info.get("feedback", []):
            if any(k in fb.lower() for k in ("consider", "high cyclomatic", "deeply nested", "pep 8")):
                findings.append({
                    "title": "Code Structure / Style Suggestion",
                    "severity": "improvement_suggestion",
                    "category": "CodeQuality",
                    "line_number": None,
                    "code_snippet": "",
                    "explanation": fb,
                    "why_it_happens": "Computed deterministically from Python AST complexity, nesting depth, docstrings, and naming inspection.",
                    "recommended_correction": fb,
                })

        return self._build_result(
            syntax_valid=True,
            syntax_error=None,
            findings=findings,
            quality_info=quality_info,
        )

    def _build_result(
        self,
        syntax_valid: bool,
        syntax_error: Optional[str],
        findings: List[Dict[str, Any]],
        quality_info: Dict[str, Any],
    ) -> Dict[str, Any]:
        counts = {
            "confirmed_error": sum(1 for f in findings if f["severity"] == "confirmed_error"),
            "warning": sum(1 for f in findings if f["severity"] == "warning"),
            "potential_issue": sum(1 for f in findings if f["severity"] == "potential_issue"),
            "improvement_suggestion": sum(1 for f in findings if f["severity"] == "improvement_suggestion"),
        }
        return {
            "syntax_valid": syntax_valid,
            "syntax_error": syntax_error,
            "findings": findings,
            "counts": counts,
            "quality_metrics": quality_info,
        }

    def _analyze_ast(self, tree: ast.Module, lines: List[str], findings: List[Dict[str, Any]]) -> None:
        scope_stack: List[_Scope] = [_Scope("module", "<module>")]
        active_loop_vars: List[Set[str]] = []

        def current_scope() -> _Scope:
            return scope_stack[-1]

        def bind_target(node: ast.AST, scope: _Scope, lineno: int) -> List[str]:
            bound: List[str] = []
            if isinstance(node, ast.Name):
                scope.defined.setdefault(node.id, lineno)
                bound.append(node.id)
            elif isinstance(node, (ast.Tuple, ast.List)):
                for elt in node.elts:
                    bound.extend(bind_target(elt, scope, lineno))
            elif isinstance(node, ast.Starred):
                bound.extend(bind_target(node.value, scope, lineno))
            return bound

        def visible_names() -> Set[str]:
            names = set(_BUILTIN_NAMES)
            for sc in scope_stack:
                names.update(sc.defined.keys())
                names.update(sc.imports.keys())
            return names

        def check_unreachable(stmts: List[ast.stmt]) -> None:
            terminated = False
            for stmt in stmts:
                if terminated:
                    findings.append({
                        "title": "Unreachable Code",
                        "severity": "warning",
                        "category": "UnreachableCode",
                        "line_number": stmt.lineno,
                        "code_snippet": _get_snippet(lines, stmt.lineno),
                        "explanation": f"Statement at line {stmt.lineno} follows a control-flow terminator and will never execute.",
                        "why_it_happens": "Code placed immediately after 'return', 'raise', 'break', or 'continue' in the same block cannot be reached.",
                        "recommended_correction": "Remove the unreachable statement or restructure the conditional branch.",
                    })
                    break
                if isinstance(stmt, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
                    terminated = True

        def visit_block(stmts: List[ast.stmt]) -> None:
            check_unreachable(stmts)
            for stmt in stmts:
                visit(stmt)

        def finalize_scope(sc: _Scope) -> None:
            # Resolve undefined reads inside this scope against visible enclosing names
            enclosing_names = set(_BUILTIN_NAMES)
            for parent in scope_stack[:-1]:
                enclosing_names.update(parent.defined.keys())
                enclosing_names.update(parent.imports.keys())

            all_known = enclosing_names | set(sc.defined.keys()) | set(sc.imports.keys())
            used_names = {name for name, _ in sc.used}

            reported_undef: Set[Tuple[str, int]] = set()
            for name, lineno in sc.used:
                if name not in all_known and (name, lineno) not in reported_undef:
                    reported_undef.add((name, lineno))
                    matches = difflib.get_close_matches(name, list(all_known), n=1, cutoff=0.72)
                    hint = f" Did you mean '{matches[0]}'?" if matches else ""
                    findings.append({
                        "title": f"Undefined Variable '{name}'",
                        "severity": "confirmed_error",
                        "category": "UndefinedVariable",
                        "line_number": lineno,
                        "code_snippet": _get_snippet(lines, lineno),
                        "explanation": f"Variable or symbol '{name}' is referenced at line {lineno} before being defined in scope.{hint}",
                        "why_it_happens": "Python raises a NameError at runtime when evaluating an identifier not bound in local, enclosing, global, or builtin scopes.",
                        "recommended_correction": f"Replace '{name}' with '{matches[0]}'." if matches else f"Define or import '{name}' before line {lineno}.",
                    })

            # Unused imports (module scope only)
            if sc.kind == "module":
                for imp_name, lineno in sc.imports.items():
                    if imp_name not in used_names and not imp_name.startswith("_"):
                        findings.append({
                            "title": f"Unused Import '{imp_name}'",
                            "severity": "warning",
                            "category": "UnusedImport",
                            "line_number": lineno,
                            "code_snippet": _get_snippet(lines, lineno),
                            "explanation": f"Imported symbol '{imp_name}' at line {lineno} is never used.",
                            "why_it_happens": "Unused imports add clutter and startup overhead.",
                            "recommended_correction": f"Remove unused import '{imp_name}' if not needed.",
                        })

            # Unused local variables (inside functions only)
            if sc.kind == "function":
                for var_name, lineno in sc.defined.items():
                    if var_name not in used_names and not var_name.startswith("_"):
                        findings.append({
                            "title": f"Unused Local Variable '{var_name}'",
                            "severity": "warning",
                            "category": "UnusedVariable",
                            "line_number": lineno,
                            "code_snippet": _get_snippet(lines, lineno),
                            "explanation": f"Variable '{var_name}' defined at line {lineno} is never read.",
                            "why_it_happens": "Either the variable is leftover dead code or another variable name was mistakenly used instead.",
                            "recommended_correction": f"Use '{var_name}' where intended or remove/prefix it with '_' if intentionally ignored.",
                        })

        def visit(node: Optional[ast.AST]) -> None:
            if node is None:
                return
            sc = current_scope()

            if isinstance(node, ast.Module):
                visit_block(node.body)
                finalize_scope(sc)
                return

            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                sc.defined.setdefault(node.name, node.lineno)
                for dec in node.decorator_list:
                    visit(dec)
                # Evaluate defaults in enclosing scope
                for d in node.args.defaults + [d for d in node.args.kw_defaults if d is not None]:
                    visit(d)
                    if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                        findings.append({
                            "title": "Mutable Default Argument",
                            "severity": "warning",
                            "category": "MutableDefaultArgument",
                            "line_number": node.lineno,
                            "code_snippet": _get_snippet(lines, node.lineno),
                            "explanation": f"Function '{node.name}' uses a mutable default argument at line {node.lineno}.",
                            "why_it_happens": "Default argument objects in Python are created once at function definition time and shared across all calls.",
                            "recommended_correction": "Use None as the default value and initialize a fresh list/dict/set inside the function body.",
                        })
                if node.returns:
                    visit(node.returns)

                fn_scope = _Scope("function", node.name)
                all_args = (
                    list(node.args.posonlyargs)
                    + list(node.args.args)
                    + list(node.args.kwonlyargs)
                )
                if node.args.vararg:
                    all_args.append(node.args.vararg)
                if node.args.kwarg:
                    all_args.append(node.args.kwarg)
                for arg in all_args:
                    fn_scope.defined.setdefault(arg.arg, arg.lineno)
                    if arg.annotation:
                        visit(arg.annotation)

                scope_stack.append(fn_scope)
                visit_block(node.body)
                finalize_scope(fn_scope)
                scope_stack.pop()
                return

            if isinstance(node, ast.ClassDef):
                sc.defined.setdefault(node.name, node.lineno)
                for b in node.bases:
                    visit(b)
                for kw in node.keywords:
                    visit(kw.value)
                for dec in node.decorator_list:
                    visit(dec)
                cls_scope = _Scope("class", node.name)
                scope_stack.append(cls_scope)
                visit_block(node.body)
                finalize_scope(cls_scope)
                scope_stack.pop()
                return

            if isinstance(node, ast.Lambda):
                for d in node.args.defaults + [d for d in node.args.kw_defaults if d is not None]:
                    visit(d)
                lam_scope = _Scope("lambda", "<lambda>")
                for arg in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs):
                    lam_scope.defined.setdefault(arg.arg, node.lineno)
                if node.args.vararg:
                    lam_scope.defined.setdefault(node.args.vararg.arg, node.lineno)
                if node.args.kwarg:
                    lam_scope.defined.setdefault(node.args.kwarg.arg, node.lineno)
                scope_stack.append(lam_scope)
                visit(node.body)
                finalize_scope(lam_scope)
                scope_stack.pop()
                return

            if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
                # First generator iterable is evaluated in enclosing scope
                if node.generators:
                    visit(node.generators[0].iter)
                comp_scope = _Scope("comprehension", "<comp>")
                scope_stack.append(comp_scope)
                for idx, gen in enumerate(node.generators):
                    if idx > 0:
                        visit(gen.iter)
                    bind_target(gen.target, comp_scope, node.lineno)
                    for cond in gen.ifs:
                        visit(cond)
                if isinstance(node, ast.DictComp):
                    visit(node.key)
                    visit(node.value)
                else:
                    visit(node.elt)
                finalize_scope(comp_scope)
                scope_stack.pop()
                return

            if isinstance(node, ast.Import):
                for alias in node.names:
                    bound_name = alias.asname or alias.name.split(".")[0]
                    sc.imports.setdefault(bound_name, node.lineno)
                return

            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name != "*":
                        bound_name = alias.asname or alias.name
                        sc.imports.setdefault(bound_name, node.lineno)
                return

            if isinstance(node, ast.Global):
                for n in node.names:
                    sc.globals_declared.add(n)
                    scope_stack[0].defined.setdefault(n, node.lineno)
                    sc.defined.setdefault(n, node.lineno)
                return

            if isinstance(node, ast.Nonlocal):
                for n in node.names:
                    sc.nonlocals_declared.add(n)
                    sc.defined.setdefault(n, node.lineno)
                return

            if isinstance(node, ast.Assign):
                visit(node.value)
                for t in node.targets:
                    if isinstance(t, ast.Name) and isinstance(node.value, ast.Name) and t.id == node.value.id:
                        findings.append({
                            "title": f"Self-Assignment '{t.id} = {t.id}'",
                            "severity": "warning",
                            "category": "RedundantCode",
                            "line_number": node.lineno,
                            "code_snippet": _get_snippet(lines, node.lineno),
                            "explanation": f"Variable '{t.id}' is assigned to itself at line {node.lineno}.",
                            "why_it_happens": "Self-assignment has no effect and often indicates a typo.",
                            "recommended_correction": "Verify whether a different source variable was intended.",
                        })
                    bind_target(t, sc, node.lineno)
                    if not isinstance(t, ast.Name):
                        visit(t)
                return

            if isinstance(node, ast.AugAssign):
                if isinstance(node.target, ast.Name):
                    sc.used.append((node.target.id, node.lineno))
                else:
                    visit(node.target)
                visit(node.value)
                return

            if isinstance(node, ast.AnnAssign):
                if node.value:
                    visit(node.value)
                visit(node.annotation)
                bind_target(node.target, sc, node.lineno)
                return

            if isinstance(node, (ast.For, ast.AsyncFor)):
                visit(node.iter)
                iter_name = node.iter.id if isinstance(node.iter, ast.Name) else None
                bound = bind_target(node.target, sc, node.lineno)
                for b in bound:
                    sc.loop_targets[b] = (node.lineno, iter_name)
                active_loop_vars.append(set(bound))
                visit_block(node.body)
                active_loop_vars.pop()
                visit_block(node.orelse)
                return

            if isinstance(node, ast.With):
                for item in node.items:
                    visit(item.context_expr)
                    if item.optional_vars:
                        bind_target(item.optional_vars, sc, node.lineno)
                visit_block(node.body)
                return

            if isinstance(node, ast.Try):
                visit_block(node.body)
                for handler in node.handlers:
                    if handler.type is None:
                        findings.append({
                            "title": "Bare 'except:' Clause",
                            "severity": "warning",
                            "category": "BroadExceptionHandling",
                            "line_number": handler.lineno,
                            "code_snippet": _get_snippet(lines, handler.lineno),
                            "explanation": f"Bare 'except:' at line {handler.lineno} catches all exceptions including SystemExit and KeyboardInterrupt.",
                            "why_it_happens": "Using 'except:' without an exception class masks real bugs and interrupts.",
                            "recommended_correction": "Catch a specific exception such as 'except ValueError as exc:' or 'except Exception as exc:'.",
                        })
                    else:
                        visit(handler.type)
                    if handler.name:
                        sc.defined.setdefault(handler.name, handler.lineno)
                    visit_block(handler.body)
                visit_block(node.orelse)
                visit_block(node.finalbody)
                return

            if isinstance(node, ast.If):
                if isinstance(node.test, ast.Constant) and isinstance(node.test.value, bool):
                    findings.append({
                        "title": f"Constant Condition 'if {node.test.value}'",
                        "severity": "warning",
                        "category": "SuspiciousCondition",
                        "line_number": node.lineno,
                        "code_snippet": _get_snippet(lines, node.lineno),
                        "explanation": f"Conditional branch at line {node.lineno} always evaluates to {node.test.value}.",
                        "why_it_happens": "Hardcoded boolean conditions make the opposite branch unreachable.",
                        "recommended_correction": "Replace the constant condition with the intended dynamic expression.",
                    })
                visit(node.test)
                visit_block(node.body)
                visit_block(node.orelse)
                return

            if isinstance(node, ast.Compare):
                for idx, op in enumerate(node.ops):
                    comparator = node.comparators[idx]
                    left = node.left if idx == 0 else node.comparators[idx - 1]
                    if isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(comparator, ast.Constant) and comparator.value is None:
                        op_str = "is None" if isinstance(op, ast.Eq) else "is not None"
                        findings.append({
                            "title": "Identity Check Preferred for None",
                            "severity": "improvement_suggestion",
                            "category": "PythonBestPractice",
                            "line_number": node.lineno,
                            "code_snippet": _get_snippet(lines, node.lineno),
                            "explanation": f"Comparison to None at line {node.lineno} uses '==' or '!=' instead of '{op_str}'.",
                            "why_it_happens": "PEP 8 recommends 'is None' / 'is not None' because custom '__eq__' methods can behave unexpectedly.",
                            "recommended_correction": f"Use '{op_str}' instead.",
                        })
                    if isinstance(op, (ast.Is, ast.IsNot)) and isinstance(comparator, ast.Constant) and isinstance(comparator.value, (int, str, float)):
                        findings.append({
                            "title": "Identity Comparison ('is') With Literal",
                            "severity": "warning",
                            "category": "SuspiciousCondition",
                            "line_number": node.lineno,
                            "code_snippet": _get_snippet(lines, node.lineno),
                            "explanation": f"Line {node.lineno} uses 'is' / 'is not' with a literal value instead of '==' / '!='.",
                            "why_it_happens": "Python object identity is not guaranteed for value equality on strings or integers outside interned caches.",
                            "recommended_correction": "Use '==' or '!=' to compare values.",
                        })
                    if isinstance(left, ast.Name) and isinstance(comparator, ast.Name) and left.id == comparator.id:
                        findings.append({
                            "title": f"Self-Comparison '{left.id}'",
                            "severity": "warning",
                            "category": "SuspiciousCondition",
                            "line_number": node.lineno,
                            "code_snippet": _get_snippet(lines, node.lineno),
                            "explanation": f"Comparing '{left.id}' against itself at line {node.lineno} is likely a logic mistake.",
                            "why_it_happens": "Usually indicates a typo where two different variables were meant to be compared.",
                            "recommended_correction": "Verify both operands in the comparison.",
                        })

            if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)):
                if isinstance(node.right, ast.Constant) and node.right.value == 0:
                    findings.append({
                        "title": "Division by Literal Zero",
                        "severity": "confirmed_error",
                        "category": "ZeroDivisionError",
                        "line_number": node.lineno,
                        "code_snippet": _get_snippet(lines, node.lineno),
                        "explanation": f"Expression at line {node.lineno} divides or takes modulo by literal 0.",
                        "why_it_happens": "Dividing by zero always raises ZeroDivisionError at runtime.",
                        "recommended_correction": "Use a non-zero divisor or guard against zero before dividing.",
                    })

            if isinstance(node, ast.Call):
                # Detect dangerous calls & potential type errors on literals
                if isinstance(node.func, ast.Name):
                    fname = node.func.id
                    if fname in ("eval", "exec"):
                        findings.append({
                            "title": f"Unsafe Dynamic Execution '{fname}()'",
                            "severity": "warning",
                            "category": "SecurityRisk",
                            "line_number": node.lineno,
                            "code_snippet": _get_snippet(lines, node.lineno),
                            "explanation": f"Call to '{fname}()' at line {node.lineno} executes arbitrary code strings.",
                            "why_it_happens": "Dynamic code execution exposes severe code-injection risks if input is untrusted.",
                            "recommended_correction": "Use 'ast.literal_eval()' for data parsing or avoid dynamic code evaluation.",
                        })
                    if fname == "len" and len(node.args) == 1 and isinstance(node.args[0], ast.Name):
                        arg_name = node.args[0].id
                        in_current_loop = any(arg_name in s for s in active_loop_vars)
                        if not in_current_loop and arg_name in sc.loop_targets:
                            for_lineno, iter_name = sc.loop_targets[arg_name]
                            iter_hint = f" Did you mean 'len({iter_name})'?" if iter_name else ""
                            findings.append({
                                "title": f"Loop Variable '{arg_name}' Passed to len() Outside Loop",
                                "severity": "potential_issue",
                                "category": "PossibleTypeOrLogicError",
                                "line_number": node.lineno,
                                "code_snippet": _get_snippet(lines, node.lineno),
                                "explanation": (
                                    f"Variable '{arg_name}' (bound by 'for' loop at line {for_lineno}) is passed to len() "
                                    f"after the loop at line {node.lineno}.{iter_hint}"
                                ),
                                "why_it_happens": "After a loop finishes, the loop variable holds the last element (e.g. an int or single item), not the collection itself.",
                                "recommended_correction": (
                                    f"Pass the collection '{iter_name}' to len({iter_name}) instead of loop element '{arg_name}'."
                                    if iter_name
                                    else f"Pass the collection rather than loop element '{arg_name}' to len()."
                                ),
                            })
                    if fname == "len" and len(node.args) == 1 and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, (int, float, bool)):
                        findings.append({
                            "title": "Invalid Type Passed to len()",
                            "severity": "confirmed_error",
                            "category": "TypeError",
                            "line_number": node.lineno,
                            "code_snippet": _get_snippet(lines, node.lineno),
                            "explanation": f"Numeric/boolean literal passed to len() at line {node.lineno} has no length.",
                            "why_it_happens": "len() only accepts sized containers or sequences.",
                            "recommended_correction": "Pass a list, string, tuple, dict, or set to len().",
                        })

                if isinstance(node.func, ast.Attribute) and node.func.attr == "system":
                    if isinstance(node.func.value, ast.Name) and node.func.value.id == "os":
                        findings.append({
                            "title": "Shell Command Execution 'os.system()'",
                            "severity": "warning",
                            "category": "SecurityRisk",
                            "line_number": node.lineno,
                            "code_snippet": _get_snippet(lines, node.lineno),
                            "explanation": f"Call to os.system() at line {node.lineno} invokes a host shell.",
                            "why_it_happens": "Spawning shells can allow command injection and fails inside restricted sandboxes.",
                            "recommended_correction": "Avoid shell invocations or use parameterized APIs.",
                        })

            if isinstance(node, ast.Name):
                if isinstance(node.ctx, ast.Load):
                    sc.used.append((node.id, node.lineno))
                elif isinstance(node.ctx, ast.Store):
                    sc.defined.setdefault(node.id, node.lineno)
                return

            if isinstance(node, ast.Attribute):
                visit(node.value)
                return

            for child in ast.iter_child_nodes(node):
                if isinstance(child, list):
                    for item in child:
                        visit(item)
                else:
                    visit(child)

        visit(tree)


static_analyzer = PythonStaticAnalyzer()
