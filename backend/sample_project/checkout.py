from cart import ShoppingCart

def checkout():
    cart = ShoppingCart()
    return cart.total()