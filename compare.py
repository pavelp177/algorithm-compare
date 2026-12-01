import pygame
import random
import math
import heapq
import time
from collections import deque

# configuration & colors
WIDTH, HEIGHT = 1280, 760
SIDEBAR_WIDTH = 340
GRAPH_AREA = pygame.Rect(SIDEBAR_WIDTH, 0, WIDTH - SIDEBAR_WIDTH, HEIGHT)

BG_COLOR = (18, 20, 26)
SIDEBAR_BG = (26, 29, 38)
PANEL_BG = (35, 39, 50)
TEXT_COLOR = (235, 238, 245)
MUTED_TEXT = (150, 158, 175)
ACCENT_BLUE = (66, 135, 245)
ACCENT_GREEN = (46, 204, 113)
ACCENT_RED = (231, 76, 60)
ACCENT_YELLOW = (241, 196, 15)
EDGE_COLOR = (55, 62, 78)
VISITED_COLOR = (75, 110, 175)
NODE_COLOR = (180, 190, 210)

# graph & pathfinding logic
class Graph:
    def __init__(self, num_nodes, bounds):
        self.num_nodes = num_nodes
        self.bounds = bounds
        self.nodes = []  # list of (x, y)
        self.adj = {}    # node_idx -> list of (neighbor_idx, euclidean_weight)
        self.traffic = {}  # edge_key -> delay multiplier (1.0 means clear)
        self.edge_usage = {}  # edge_key -> how often it appears in popular routes
        self.generate()

    def generate(self):
        self.nodes.clear()
        self.adj.clear()
        self.traffic.clear()
        self.edge_usage.clear()
        pad = 35
        min_x, max_x = self.bounds.left + pad, self.bounds.right - pad
        min_y, max_y = self.bounds.top + pad, self.bounds.bottom - pad

# generate random node coordinates with slight spacing bias
        min_dist = max(8, int(450 / math.sqrt(max(1, self.num_nodes))))
        attempts = 0
        while len(self.nodes) < self.num_nodes and attempts < self.num_nodes * 30:
            x = random.randint(min_x, max_x)
            y = random.randint(min_y, max_y)
            if all(math.hypot(x - nx, y - ny) >= min_dist for nx, ny in self.nodes):
                self.nodes.append((x, y))
            attempts += 1

# fill remaining if density cap was reached
        while len(self.nodes) < self.num_nodes:
            self.nodes.append((random.randint(min_x, max_x), random.randint(min_y, max_y)))

        for i in range(self.num_nodes):
            self.adj[i] = []

# build a connected graph:
# create a minimum spanning tree (prim's) so the network is guaranteed connected
        if self.num_nodes > 1:
            connected = {0}
            unconnected = set(range(1, self.num_nodes))
            while unconnected:
                best_u, best_v, best_d = None, None, float('inf')
                for u in connected:
                    ux, uy = self.nodes[u]
                    for v in unconnected:
                        vx, vy = self.nodes[v]
                        d = math.hypot(ux - vx, uy - vy)
                        if d < best_d:
                            best_u, best_v, best_d = u, v, d
                self._add_edge(best_u, best_v, best_d)
                connected.add(best_v)
                unconnected.remove(best_v)

# add k-nearest neighbors to create realistic alternate routes/cycles
        k = min(3, self.num_nodes - 1)
        for i in range(self.num_nodes):
            ix, iy = self.nodes[i]
            distances = []
            for j in range(self.num_nodes):
                if i != j:
                    jx, jy = self.nodes[j]
                    distances.append((math.hypot(ix - jx, iy - jy), j))
            distances.sort()
            for dist, j in distances[:k]:
                self._add_edge(i, j, dist)

        self.apply_traffic()

    def _add_edge(self, u, v, weight):
        if not any(nbr == v for nbr, _ in self.adj[u]):
            self.adj[u].append((v, weight))
            self.adj[v].append((u, weight))

    def _edge_key(self, u, v):
        return frozenset((min(u, v), max(u, v)))

    def _shortest_path_base(self, start, goal):
        pq = [(0.0, start)]
        best_cost = {start: 0.0}
        came_from = {start: None}

        while pq:
            curr_cost, curr = heapq.heappop(pq)
            if curr_cost > best_cost.get(curr, float('inf')):
                continue
            if curr == goal:
                break
            for nxt, weight in self.adj[curr]:
                new_cost = curr_cost + weight
                if new_cost < best_cost.get(nxt, float('inf')):
                    best_cost[nxt] = new_cost
                    came_from[nxt] = curr
                    heapq.heappush(pq, (new_cost, nxt))

        if goal not in came_from:
            return []

        path = []
        curr = goal
        while curr is not None:
            path.append(curr)
            curr = came_from[curr]
        path.reverse()
        return path

    def apply_traffic(self):
        self.edge_usage.clear()
        self.traffic.clear()

        sample_count = max(30, min(220, self.num_nodes * 4))
        for _ in range(sample_count):
            start = random.randrange(self.num_nodes)
            goal = random.randrange(self.num_nodes)
            if start == goal:
                continue
            path = self._shortest_path_base(start, goal)
            for u, v in zip(path[:-1], path[1:]):
                key = self._edge_key(u, v)
                self.edge_usage[key] = self.edge_usage.get(key, 0) + 1

        if not self.edge_usage:
            for u in range(self.num_nodes):
                for v, _ in self.adj[u]:
                    if u < v:
                        self.edge_usage[self._edge_key(u, v)] = 1

        usage_values = list(self.edge_usage.values())
        max_usage = max(usage_values)
        if max_usage <= 0:
            max_usage = 1

        for edge_key, count in self.edge_usage.items():
            popularity = count / max_usage
            if popularity >= 0.75:
                self.traffic[edge_key] = 1.8 + popularity * 1.8
            elif popularity >= 0.45:
                self.traffic[edge_key] = 1.35 + popularity * 0.9
            else:
                self.traffic[edge_key] = 1.0 + popularity * 0.2

    def get_edge_cost(self, u, v):
        edge_key = self._edge_key(u, v)
        base_cost = None
        for nbr, w in self.adj[u]:
            if nbr == v:
                base_cost = w
                break
        if base_cost is None:
            return 0.0
        multiplier = self.traffic.get(edge_key, 1.0)
        return base_cost * multiplier

    def is_traffic_edge(self, u, v):
        return self._edge_key(u, v) in self.traffic


def run_bfs(graph, start, goal):
    t0 = time.perf_counter()
    queue = deque([start])
    came_from = {start: None}
    visited_order = []

    while queue:
        curr = queue.popleft()
        visited_order.append(curr)
        if curr == goal:
            break
        for nxt, _ in graph.adj[curr]:
            if nxt not in came_from:
                came_from[nxt] = curr
                queue.append(nxt)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    path, cost, delay_cost = reconstruct_path(graph, came_from, start, goal)
    return {
        "name": "BFS (Unweighted)",
        "time_ms": elapsed_ms,
        "visited": visited_order,
        "path": path,
        "cost": cost,
        "delay_cost": delay_cost,
    }


def run_dijkstra(graph, start, goal):
    t0 = time.perf_counter()
    pq = [(0.0, start)]
    came_from = {start: None}
    cost_so_far = {start: 0.0}
    visited_order = []

    while pq:
        curr_cost, curr = heapq.heappop(pq)
        if curr_cost > cost_so_far.get(curr, float('inf')):
            continue
        visited_order.append(curr)
        if curr == goal:
            break
        for nxt, _ in graph.adj[curr]:
            edge_cost = graph.get_edge_cost(curr, nxt)
            new_cost = curr_cost + edge_cost
            if new_cost < cost_so_far.get(nxt, float('inf')):
                cost_so_far[nxt] = new_cost
                came_from[nxt] = curr
                heapq.heappush(pq, (new_cost, nxt))

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    path, cost, delay_cost = reconstruct_path(graph, came_from, start, goal)
    return {
        "name": "Dijkstra",
        "time_ms": elapsed_ms,
        "visited": visited_order,
        "path": path,
        "cost": cost,
        "delay_cost": delay_cost,
    }


def run_astar(graph, start, goal):
    t0 = time.perf_counter()
    gx, gy = graph.nodes[goal]

    def heuristic(node_idx):
        nx, ny = graph.nodes[node_idx]
        return math.hypot(nx - gx, ny - gy)

    pq = [(heuristic(start), 0.0, start)]
    came_from = {start: None}
    cost_so_far = {start: 0.0}
    visited_order = []

    while pq:
        _, curr_cost, curr = heapq.heappop(pq)
        if curr_cost > cost_so_far.get(curr, float('inf')):
            continue
        visited_order.append(curr)
        if curr == goal:
            break
        for nxt, _ in graph.adj[curr]:
            edge_cost = graph.get_edge_cost(curr, nxt)
            new_cost = curr_cost + edge_cost
            if new_cost < cost_so_far.get(nxt, float('inf')):
                cost_so_far[nxt] = new_cost
                came_from[nxt] = curr
                priority = new_cost + heuristic(nxt)
                heapq.heappush(pq, (priority, new_cost, nxt))

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    path, cost, delay_cost = reconstruct_path(graph, came_from, start, goal)
    return {
        "name": "Static A* (Euclidean)",
        "time_ms": elapsed_ms,
        "visited": visited_order,
        "path": path,
        "cost": cost,
        "delay_cost": delay_cost,
    }


def reconstruct_path(graph, came_from, start, goal):
    if goal not in came_from:
        return [], 0.0, 0.0
    path = []
    curr = goal
    while curr is not None:
        path.append(curr)
        curr = came_from[curr]
    path.reverse()

    base_cost = 0.0
    total_cost = 0.0
    for i in range(len(path) - 1):
        u, v = path[i], path[i + 1]
        for nbr, w in graph.adj[u]:
            if nbr == v:
                base_cost += w
                total_cost += graph.get_edge_cost(u, v)
                break
    delay_cost = max(0.0, total_cost - base_cost)
    return path, total_cost, delay_cost


# ui components
class Button:
    def __init__(self, rect, text, color=ACCENT_BLUE):
        self.rect = pygame.Rect(rect)
        self.text = text
        self.color = color

    def draw(self, surface, font, active=False):
        bg = tuple(min(255, c + 25) for c in self.color) if active else self.color
        pygame.draw.rect(surface, bg, self.rect, border_radius=8)
        if active:
            pygame.draw.rect(surface, TEXT_COLOR, self.rect, 2, border_radius=8)
        txt_surf = font.render(self.text, True, (255, 255, 255))
        surface.blit(txt_surf, txt_surf.get_rect(center=self.rect.center))

    def is_clicked(self, pos):
        return self.rect.collidepoint(pos)


# main application
def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Pathfinding Benchmark: BFS vs Dijkstra vs Static A*")
    clock = pygame.time.Clock()

    font_title = pygame.font.SysFont("segoeui", 20, bold=True)
    font_bold = pygame.font.SysFont("segoeui", 15, bold=True)
    font_reg = pygame.font.SysFont("segoeui", 14)
    font_mono = pygame.font.SysFont("consolas", 14)

# state
    node_input_text = "80"
    input_active = False
    graph = Graph(80, GRAPH_AREA)
    start_node = 0
    goal_node = graph.num_nodes - 1

    results = []
    selected_algo_idx = 2  # default view: static a*

# ui widgets
    input_box = pygame.Rect(20, 75, 165, 36)
    btn_generate = Button((195, 75, 125, 36), "Generate", ACCENT_BLUE)
    btn_run = Button((20, 195, 300, 40), "Run Benchmark", ACCENT_GREEN)

    algo_buttons = [
        Button((20, 285, 95, 32), "BFS", PANEL_BG),
        Button((122, 285, 95, 32), "Dijkstra", PANEL_BG),
        Button((224, 285, 96, 32), "A*", PANEL_BG),
    ]

    def execute_benchmark():
        nonlocal results, selected_algo_idx
        if start_node is None or goal_node is None:
            return
# run each algorithm and record pure execution time
        res_bfs = run_bfs(graph, start_node, goal_node)
        res_dij = run_dijkstra(graph, start_node, goal_node)
        res_ast = run_astar(graph, start_node, goal_node)
        results = [res_bfs, res_dij, res_ast]

    execute_benchmark()

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.MOUSEBUTTONDOWN:
                pos = event.pos
                input_active = input_box.collidepoint(pos)

                if btn_generate.is_clicked(pos):
                    try:
                        count = max(2, min(1500, int(node_input_text)))
                    except ValueError:
                        count = 50
                    node_input_text = str(count)
                    graph = Graph(count, GRAPH_AREA)
                    start_node = 0
                    goal_node = count - 1
                    results = []
                    execute_benchmark()

                elif btn_run.is_clicked(pos):
                    execute_benchmark()

                for idx, btn in enumerate(algo_buttons):
                    if btn.is_clicked(pos):
                        selected_algo_idx = idx

# node selection on graph canvas
                if GRAPH_AREA.collidepoint(pos):
                    closest_idx = None
                    closest_dist = 18.0  # click radius
                    for idx, (nx, ny) in enumerate(graph.nodes):
                        d = math.hypot(pos[0] - nx, pos[1] - ny)
                        if d < closest_dist:
                            closest_dist = d
                            closest_idx = idx

                    if closest_idx is not None:
                        if event.button == 1 and closest_idx != goal_node:
                            start_node = closest_idx
                            execute_benchmark()
                        elif event.button == 3 and closest_idx != start_node:
                            goal_node = closest_idx
                            execute_benchmark()

            elif event.type == pygame.KEYDOWN and input_active:
                if event.key == pygame.K_RETURN:
                    input_active = False
                    try:
                        count = max(2, min(1500, int(node_input_text)))
                    except ValueError:
                        count = 50
                    node_input_text = str(count)
                    graph = Graph(count, GRAPH_AREA)
                    start_node = 0
                    goal_node = count - 1
                    execute_benchmark()
                elif event.key == pygame.K_BACKSPACE:
                    node_input_text = node_input_text[:-1]
                elif event.unicode.isdigit() and len(node_input_text) < 4:
                    node_input_text += event.unicode

# rendering
        screen.fill(BG_COLOR)

# draw graph edges
        for u, neighbors in graph.adj.items():
            ux, uy = graph.nodes[u]
            for v, _ in neighbors:
                if u < v:
                    if graph.is_traffic_edge(u, v):
                        pygame.draw.line(screen, (70, 40, 25), (ux, uy), graph.nodes[v], 6)
                        pygame.draw.line(screen, (255, 158, 70), (ux, uy), graph.nodes[v], 3)
                    else:
                        pygame.draw.line(screen, EDGE_COLOR, (ux, uy), graph.nodes[v], 1)

# draw selected algorithm's explored space & final path
        active_res = results[selected_algo_idx] if results else None
        if active_res:
# highlight explored edges/nodes
            visited_set = set(active_res["visited"])
            for u in visited_set:
                ux, uy = graph.nodes[u]
                for v, _ in graph.adj[u]:
                    if v in visited_set and u < v:
                        pygame.draw.line(screen, (48, 70, 115), (ux, uy), graph.nodes[v], 2)

# draw winning path
            path = active_res["path"]
            for i in range(len(path) - 1):
                u, v = path[i], path[i + 1]
                if graph.is_traffic_edge(u, v):
                    pygame.draw.line(screen, ACCENT_RED, graph.nodes[u], graph.nodes[v], 5)
                else:
                    pygame.draw.line(screen, ACCENT_YELLOW, graph.nodes[u], graph.nodes[v], 4)

# draw nodes
        visited_set = set(active_res["visited"]) if active_res else set()
        node_radius = 6 if graph.num_nodes <= 150 else (4 if graph.num_nodes <= 500 else 3)

        for idx, (nx, ny) in enumerate(graph.nodes):
            if idx == start_node:
                pygame.draw.circle(screen, ACCENT_GREEN, (nx, ny), node_radius + 4)
                pygame.draw.circle(screen, (255, 255, 255), (nx, ny), node_radius + 4, 2)
            elif idx == goal_node:
                pygame.draw.circle(screen, ACCENT_RED, (nx, ny), node_radius + 4)
                pygame.draw.circle(screen, (255, 255, 255), (nx, ny), node_radius + 4, 2)
            elif idx in visited_set:
                pygame.draw.circle(screen, VISITED_COLOR, (nx, ny), node_radius)
            else:
                pygame.draw.circle(screen, NODE_COLOR, (nx, ny), node_radius)

# draw sidebar ui
        pygame.draw.rect(screen, SIDEBAR_BG, (0, 0, SIDEBAR_WIDTH, HEIGHT))
        pygame.draw.line(screen, (45, 50, 65), (SIDEBAR_WIDTH, 0), (SIDEBAR_WIDTH, HEIGHT), 2)
        pygame.draw.rect(screen, (33, 36, 47), (18, 16, SIDEBAR_WIDTH - 36, 52), border_radius=12)

        screen.blit(font_title.render("Pathfinding Benchmark", True, TEXT_COLOR), (20, 20))
        screen.blit(font_reg.render("Node Count (2 - 1500):", True, MUTED_TEXT), (20, 52))

# input box
        pygame.draw.rect(screen, PANEL_BG, input_box, border_radius=6)
        border_col = ACCENT_BLUE if input_active else (70, 78, 95)
        pygame.draw.rect(screen, border_col, input_box, 2, border_radius=6)
        txt_surface = font_mono.render(node_input_text, True, TEXT_COLOR)
        screen.blit(txt_surface, (input_box.x + 10, input_box.y + 10))

        btn_generate.draw(screen, font_bold)

# instructions
        screen.blit(font_bold.render("Controls:", True, TEXT_COLOR), (20, 128))
        screen.blit(font_reg.render("• Left-Click node: Set Start (Green)", True, ACCENT_GREEN), (20, 150))
        screen.blit(font_reg.render("• Right-Click node: Set Goal (Red)", True, ACCENT_RED), (20, 170))
        screen.blit(font_reg.render("• Hotspots = popular routes with added delay", True, ACCENT_YELLOW), (20, 190))

        btn_run.draw(screen, font_bold)

# visualization toggle
        screen.blit(font_bold.render("Inspect Explored Path:", True, TEXT_COLOR), (20, 255))
        for idx, btn in enumerate(algo_buttons):
            btn.draw(screen, font_bold, active=(idx == selected_algo_idx))

# benchmark results cards
        screen.blit(font_bold.render("Execution Results:", True, TEXT_COLOR), (20, 338))
        y_offset = 368
        for idx, res in enumerate(results):
            card_rect = pygame.Rect(20, y_offset, 300, 112)
            pygame.draw.rect(screen, (28, 32, 42), (card_rect.x + 2, card_rect.y + 2, card_rect.w, card_rect.h), border_radius=10)
            pygame.draw.rect(screen, PANEL_BG, card_rect, border_radius=10)
            if idx == selected_algo_idx:
                pygame.draw.rect(screen, ACCENT_YELLOW, card_rect, 2, border_radius=10)

            screen.blit(font_bold.render(res["name"], True, TEXT_COLOR), (32, y_offset + 10))
            screen.blit(
                font_mono.render(f"Time:     {res['time_ms']:.4f} ms", True, ACCENT_YELLOW),
                (32, y_offset + 36),
            )
            screen.blit(
                font_mono.render(f"Visited:  {len(res['visited'])} / {graph.num_nodes} nodes", True, MUTED_TEXT),
                (32, y_offset + 58),
            )
            screen.blit(
                font_mono.render(f"Distance: {res['cost']:.1f} px", True, MUTED_TEXT),
                (32, y_offset + 80),
            )
            screen.blit(
                font_mono.render(f"Delay:    {res['delay_cost']:.1f} px", True, ACCENT_RED),
                (32, y_offset + 98),
            )
            y_offset += 124

        pygame.display.flip()
        clock.tick(60)

    pygame.quit()


if __name__ == "__main__":
    main()
