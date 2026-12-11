
from app.code_intelligence.dependency_mapper.project_mapper import (
    map_python_project,
    get_affected_functions,
)

graph = map_python_project("sample_project")

print("\nCROSS-FILE DEPENDENCY GRAPH")

print("\nNODES:")
for node, data in graph.nodes(data=True):
    print(node, data)

print("\nEDGES:")
for source, target, data in graph.edges(data=True):
    print(source, "->", target, data)

print("\nAFFECTED FUNCTIONS:")
changed = "pricing.calculate_discount"
print(
    changed,
    "may affect:",
    get_affected_functions(graph, changed)
)
