from app.llm import llm


response = llm.invoke(
    "You are PR Sentinel. Explain what a Python function dependency is in two sentences."
)

print("\nQWEN RESPONSE:\n")
print(response.content)
