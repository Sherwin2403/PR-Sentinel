
from app.agents.dependency_mapper import analyze_dependencies

report = analyze_dependencies(
    project_path="sample_project",
    changed_functions=["pricing.calculate_discount"],
)

print("\nPR SENTINEL DEPENDENCY ANALYSIS")
print(report)
