import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

products = [
    {"id": 1, "name": "Nova Laptop Stand", "price": 6.54},
    {"id": 2, "name": "Pulse Keyboard", "price": 246.13},
    {"id": 3, "name": "Vertex Headset", "price": 5.52},
    {"id": 4, "name": "Quartz Backpack", "price": 309.08},
]
last_id = 4


def is_price(value):
    return type(value) in (int, float) and value >= 0


class Handler(BaseHTTPRequestHandler):
    def answer(self, status, body=None):
        self.send_response(status)
        if body is not None:
            self.send_header("Content-Type", "application/json")
        self.end_headers()
        if body is not None:
            self.wfile.write(json.dumps(body).encode())

    def find_product(self):
        parts = urlsplit(self.path).path.split("/")
        if len(parts) != 3 or parts[:2] != ["", "products"]:
            self.answer(404, {"detail": "Not found"})
        elif not parts[2].isdigit():
            self.answer(422, {"detail": "The product id must be a number"})
        else:
            for product in products:
                if product["id"] == int(parts[2]):
                    return product
            self.answer(404, {"detail": "Product not found"})
        return None

    def read_body(self):
        try:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        except ValueError:
            data = None
        return data if type(data) is dict else {}

    def do_GET(self):
        if urlsplit(self.path).path == "/products":
            self.answer(200, {"items": products, "total": len(products)})
            return
        product = self.find_product()
        if product is not None:
            self.answer(200, product)

    def do_POST(self):
        global last_id
        if urlsplit(self.path).path != "/products":
            self.answer(404, {"detail": "Not found"})
            return
        data = self.read_body()
        name, price = data.get("name"), data.get("price")
        if type(name) is not str or name == "" or not is_price(price):
            self.answer(422, {"detail": "Send a JSON object with a name and a price"})
            return
        last_id += 1
        product = {"id": last_id, "name": name, "price": price}
        products.append(product)
        self.answer(201, product)

    def do_PATCH(self):
        data = self.read_body()
        product = self.find_product()
        if product is None:
            return
        if not is_price(data.get("price")):
            self.answer(422, {"detail": "Send a JSON object with a price"})
            return
        product["price"] = data["price"]
        self.answer(200, product)

    def do_DELETE(self):
        product = self.find_product()
        if product is not None:
            products.remove(product)
            self.answer(204)


server = HTTPServer(("127.0.0.1", 8000), Handler)
print("The demo server listens on http://127.0.0.1:8000")
print("Press Ctrl + C to stop it.")
try:
    server.serve_forever()
except KeyboardInterrupt:
    print("The demo server stopped.")
