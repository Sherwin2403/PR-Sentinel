
from app.code_intelligence.dependency_mapper.python_parser import (
    extract_code_info
)

sample_code = """
import math
from utils import calculate

def calculate_discount(price, discount):
    return price - (price * discount / 100)

class ShoppingCart:
    def total(self):
        calculate_discount(100, 10)
        return math.ceil(90)
"""

result = extract_code_info(sample_code)

print("\nDEFINITIONS:")
for item in result["definitions"]:
    print(item)

print("\nIMPORTS:")
for item in result["imports"]:
    print(item)

print("\nFUNCTION CALLS:")
for item in result["calls"]:
    print(item)
