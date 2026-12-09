
from app.code_intelligence.dependency_mapper.project_mapper import (
    map_python_project,
    get_affected_functions,
)


def analyze_dependencies(
    project_path: str,
    changed_functions: list[str],
) -> dict:

    graph = map_python_project(project_path)

    results = []

    for function in changed_functions:
        if function not in graph:
            results.append({
                "changed_function": function,
                "found": False,
                "affected_functions": [],
            })
            continue

        affected = get_affected_functions(graph, function)

        results.append({
            "changed_function": function,
            "found": True,
            "affected_functions": affected,
            "impact_count": len(affected),
        })

    return {
        "total_nodes": graph.number_of_nodes(),
        "total_dependencies": graph.number_of_edges(),
        "analysis": results,
    }
