# Simple Inventory Management System


from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional, Any
from collections import deque
import heapq

# -----------------------------
# Products & Catalog
# -----------------------------
@dataclass
class Product:
    sku: str
    name: str
    unit_cost: float  # for simple products

    def cost(self, catalog: "Catalog") -> float:
        # simple product → just its own unit cost
        return self.unit_cost


@dataclass
class CompositeProduct(Product):
    # list of (part_sku, quantity)
    parts: List[Tuple[str, int]]

    def cost(self, catalog: "Catalog") -> float:
        """Recursively sum cost of parts.
        Base case: leaf product → Product.cost
        Recursive case: sum(q * cost(part))
        """
        total = 0.0
        for part_sku, qty in self.parts:
            part = catalog.get(part_sku)
            total += qty * part.cost(catalog)
        return total


class Catalog:
    def __init__(self) -> None:
        self.items: Dict[str, Product] = {}

    def add(self, p: Product) -> None:
        self.items[p.sku] = p

    def get(self, sku: str) -> Product:
        if sku not in self.items:
            raise KeyError(f"Unknown SKU: {sku}")
        return self.items[sku]


# -----------------------------
# Inventory + Linked-List Ledger
# -----------------------------
class LedgerNode:
    def __init__(self, action: str, sku: str, qty: int, meta: Optional[Dict[str, Any]] = None):
        self.action = action
        self.sku = sku
        self.qty = qty
        self.meta = meta or {}
        self.next: Optional["LedgerNode"] = None  # singly linked list


class TransactionLedger:
    def __init__(self) -> None:
        self.head: Optional[LedgerNode] = None
        self.tail: Optional[LedgerNode] = None
        self.count = 0

    def append(self, action: str, sku: str, qty: int, **meta: Any) -> None:
        node = LedgerNode(action, sku, qty, meta)
        self.count += 1
        if self.tail is None:        # empty list
            self.head = self.tail = node
        else:                        # add at end
            self.tail.next = node
            self.tail = node

    def __iter__(self):
        cur = self.head
        while cur:
            yield cur
            cur = cur.next


class Inventory:
    def __init__(self, catalog: Catalog) -> None:
        self.catalog = catalog
        self.on_hand: Dict[str, int] = {}   # sku -> quantity
        self.ledger = TransactionLedger()

    def add_stock(self, sku: str, qty: int, reason: str = "RESTOCK") -> None:
        if qty <= 0:
            raise ValueError("qty must be positive")
        self._check_sku(sku)
        self.on_hand[sku] = self.on_hand.get(sku, 0) + qty
        self.ledger.append("ADD", sku, qty, reason=reason)

    def remove_stock(self, sku: str, qty: int, reason: str = "SHIP") -> None:
        if qty <= 0:
            raise ValueError("qty must be positive")
        self._check_sku(sku)
        if self.on_hand.get(sku, 0) < qty:
            raise ValueError("insufficient stock")
        self.on_hand[sku] -= qty
        self.ledger.append("REMOVE", sku, qty, reason=reason)

    def available(self, sku: str) -> int:
        self._check_sku(sku)
        return self.on_hand.get(sku, 0)

    def _check_sku(self, sku: str) -> None:
        if sku not in self.catalog.items:
            raise KeyError(f"SKU {sku} not in catalog")


# -----------------------------
# Orders: FIFO Queue + Priority Queue for Backorders
# -----------------------------
@dataclass
class Order:
    order_id: int
    sku: str
    qty: int
    priority: int = 100  # smaller = higher priority


class OrderQueue:
    def __init__(self) -> None:
        self.q: deque[Order] = deque()  # FIFO
        self._next_id = 0

    def enqueue(self, sku: str, qty: int) -> Order:
        self._next_id += 1
        o = Order(self._next_id, sku, qty)
        self.q.append(o)
        return o

    def dequeue(self) -> Optional[Order]:
        return self.q.popleft() if self.q else None


class BackorderPQ:
    def __init__(self) -> None:
        self.h: List[Tuple[int, int, Order]] = []
        self.t = 0  # tiebreaker for FIFO among same priority

    def push(self, o: Order) -> None:
        self.t += 1
        heapq.heappush(self.h, (o.priority, self.t, o))  # min-heap

    def pop(self) -> Optional[Order]:
        return heapq.heappop(self.h)[2] if self.h else None

    def __len__(self) -> int:
        return len(self.h)


# -----------------------------
# Truck Loader: Stack (LIFO)
# -----------------------------
class TruckStack:
    def __init__(self) -> None:
        self.stack: List[Tuple[str, int]] = []  # (sku, qty)

    def load(self, sku: str, qty: int) -> None:
        self.stack.append((sku, qty))  # push

    def unload(self) -> Optional[Tuple[str, int]]:
        return self.stack.pop() if self.stack else None  # pop

    def peek(self) -> Optional[Tuple[str, int]]:
        return self.stack[-1] if self.stack else None


# -----------------------------
# 2D List Report (Lists & Matrices)
# -----------------------------
# Expect: rows like [sku, name, on_hand, unit_cost]
def inventory_report(table: List[List[Any]]) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    total_units = 0
    total_value = 0.0

    for r in table:
        item = {"sku": r[0], "name": r[1], "on_hand": int(r[2]), "unit_cost": float(r[3])}
        rows.append(item)
        total_units += item["on_hand"]
        total_value += item["on_hand"] * item["unit_cost"]

    return {
        "rows": rows,
        "total_skus": len(rows),
        "total_units": total_units,
        "inventory_value": round(total_value, 2),
    }


class Warehouse:
    def __init__(self) -> None:
        self.catalog = Catalog()
        self.inv = Inventory(self.catalog)
        self.orders = OrderQueue()
        self.backorders = BackorderPQ()
        self.truck = TruckStack()

    # manager ops (functions + loops)
    def add_product(self, p: Product) -> None:
        self.catalog.add(p)

    # Accept an optional reason; menu passes "UI"
    def adjust_stock(self, sku: str, delta: int, reason: str = "ADJUST") -> None:
        if delta > 0:
            self.inv.add_stock(sku, delta, reason)
        elif delta < 0:
            self.inv.remove_stock(sku, -delta, reason)
        # delta == 0: no-op

    def place_order(self, sku: str, qty: int) -> Order:
        return self.orders.enqueue(sku, qty)  # return an Order object

    def process_next(self) -> Optional[str]:
        o = self.orders.dequeue()
        if not o:
            return None
        if self.inv.available(o.sku) >= o.qty:
            self.inv.remove_stock(o.sku, o.qty, reason=f"ORDER#{o.order_id}")
            self.truck.load(o.sku, o.qty)
            return f"Order {o.order_id} shipped."
        # backorder
        shortage = o.qty - self.inv.available(o.sku)
        o.priority = 10 + shortage
        self.backorders.push(o)
        return f"Order {o.order_id} backordered."

    def restock(self, sku: str, qty: int) -> List[str]:
        msgs: List[str] = []
        self.inv.add_stock(sku, qty, reason="RESTOCK")
        keep: List[Order] = []
        while len(self.backorders):
            o = self.backorders.pop()
            if o.sku == sku and self.inv.available(sku) >= o.qty:
                self.inv.remove_stock(sku, o.qty, reason=f"BACKORDER#{o.order_id}")
                self.truck.load(sku, o.qty)
                msgs.append(f"Backorder {o.order_id} filled")
            else:
                keep.append(o)
        for o in keep:
            self.backorders.push(o)
        return msgs

    def product_cost(self, sku: str) -> float:
        return self.catalog.get(sku).cost(self.catalog)


# -----------------------------
#UI
# -----------------------------
def _menu() -> None:
    print("\nSimple Inventory — Menu")
    print("1) Add Product")
    print("2) Add Composite Product")
    print("3) Add Stock")
    print("4) Place Order")
    print("5) Process Next Order")
    print("6) Restock & Fill Backorders")
    print("7) Show Inventory Report")
    print("8) Show Ledger")
    print("9) Show Truck Top")
    print("10) Show Product Cost")
    print("0) Quit")


if __name__ == "__main__":
    w = Warehouse()
    while True:
        try:
            _menu()
            choice = input("Choose: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break

        try:
            if choice == "1":
                sku = input("SKU: ").strip()
                name = input("Name: ").strip()
                unit_cost = float(input("Unit cost: ").strip())
                w.add_product(Product(sku, name, unit_cost))
                print("Added product.")

            elif choice == "2":
                sku = input("SKU: ").strip()
                name = input("Name: ").strip()
                parts_count = int(input("How many parts? ").strip())
                parts: List[Tuple[str, int]] = []
                for i in range(parts_count):
                    ps = input(f" Part {i+1} SKU: ").strip()
                    pq = int(input(f" Quantity of {ps}: ").strip())
                    parts.append((ps, pq))
                w.add_product(CompositeProduct(sku, name, 0.0, parts=parts))
                print("Added composite product.")

            elif choice == "3":
                sku = input("SKU to stock: ").strip()
                qty = int(input("Quantity (+): ").strip())
                w.adjust_stock(sku, qty, "UI")
                print(f"On-hand for {sku}: {w.inv.available(sku)}")

            elif choice == "4":
                sku = input("SKU to order: ").strip()
                qty = int(input("Quantity: ").strip())
                o = w.place_order(sku, qty)
                print(f"Order #{o.order_id} placed.")

            elif choice == "5":
                msg = w.process_next()
                print(msg or "No orders in queue.")

            elif choice == "6":
                sku = input("SKU to restock: ").strip()
                qty = int(input("Quantity: ").strip())
                msgs = w.restock(sku, qty)
                if msgs:
                    for m in msgs:
                        print(m)
                else:
                    print("No backorders filled.")

            elif choice == "7":
                table: List[List[Any]] = []
                for p in w.catalog.items.values():
                    table.append([p.sku, p.name, w.inv.available(p.sku), p.cost(w.catalog)])
                rep = inventory_report(table)
                print(f"SKUs={rep['total_skus']} Units={rep['total_units']} Value={rep['inventory_value']}")
                for row in rep["rows"]:
                    print(f"  {row['sku']} | {row['name']} | on_hand={row['on_hand']} | unit_cost={row['unit_cost']}")

            elif choice == "8":
                empty = True
                for node in w.inv.ledger:
                    empty = False
                    print(node.action, node.sku, node.qty, node.meta)
                if empty:
                    print("Ledger is empty.")

            elif choice == "9":
                print("Top of truck:", w.truck.peek())

            elif choice == "10":
                sku = input("SKU: ").strip()
                print("Cost:", w.product_cost(sku))

            elif choice == "0":
                print("Bye!")
                break

            else:
                print("Choose a number from the menu.")

        except Exception as e:
            print("Error:", e)
