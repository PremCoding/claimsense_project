import ast
from pathlib import Path


def _decorated_routes():
    source = Path(__file__).parents[1] / "api" / "app" / "main.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    routes = {}
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                continue
            if not isinstance(decorator.func.value, ast.Name) or decorator.func.value.id != "app":
                continue
            method = decorator.func.attr.upper()
            if decorator.args and isinstance(decorator.args[0], ast.Constant):
                routes[decorator.args[0].value] = method
    return routes


def test_api_route_methods_are_explicit_and_correct():
    assert _decorated_routes() == {
        "/health": "GET",
        "/metrics": "GET",
        "/claims": "GET",
        "/claims/{claim_id}": "GET",
        "/claims/{claim_id}/triage/run": "POST",
        "/claims/{claim_id}/triage": "POST",
        "/approvals/{thread_id}": "POST",
        "/evaluation/results": "GET",
        "/evaluation/run": "POST",
    }


def test_triage_is_post_not_get():
    assert _decorated_routes()["/claims/{claim_id}/triage"] == "POST"


def test_evaluation_results_route_is_get():
    assert _decorated_routes()["/evaluation/results"] == "GET"
