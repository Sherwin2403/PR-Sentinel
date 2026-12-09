
from app.code_intelligence.dependency_mapper.python_parser import (
    extract_code_info
)
from app.code_intelligence.dependency_mapper.graph_builder import (
    build_dependency_graph,
    get_dependency_report,
)

sample_code = """
def calculate_discount(price, discount):
    return price - (price * discount / 100)

class ShoppingCart:
    def total(self):
        calculate_discount(100, 10)
        return 90
"""

code_info = extract_code_info(sample_code)

graph = build_dependency_graph(code_info)

report = get_dependency_report(graph)

print("\nDEPENDENCY GRAPH REPORT")
print("Nodes:", report["nodes"])
print("Edges:", report["edges"])
print("Total nodes:", report["node_count"])
print("Total edges:", report["edge_count"])
