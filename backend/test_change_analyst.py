from app.agents.change_analyst import analyze_changes


sample_diff = """
diff --git a/shop.py b/shop.py
--- a/shop.py
+++ b/shop.py
@@
 def calculate_discount(price, discount):
-    return price - (price * discount / 100)
+    if discount < 0:
+        raise ValueError("Discount cannot be negative")
+    return price - (price * discount / 100)
"""


result = analyze_changes(sample_diff)

print("\nPR SENTINEL - CHANGE ANALYST REPORT\n")
print(result)
