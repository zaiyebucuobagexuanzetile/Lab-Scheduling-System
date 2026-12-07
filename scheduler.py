# -*- coding: utf-8 -*-
"""实验室智能排课系统核心模块。
负责基础数据结构、数据管理、占用矩阵和排课算法。
核心排序、回溯及图算法均由本程序自行实现。
"""

from dataclasses import dataclass, field
from typing import List
import csv
import time

DAYS = ["周一", "周二", "周三", "周四", "周五"]
PERIODS = ["上午", "下午"]
SLOT_COUNT = 20
MORNING_TIME = "08:00-11:25"
AFTERNOON_TIME = "13:45-17:10"


def slot_text(slot: int) -> str:
    if not 0 <= slot < SLOT_COUNT:
        raise ValueError("时段编号必须在0～19之间")
    day = slot // 2
    period = slot % 2
    week = day // 5 + 1
    return f"第{week}周 {DAYS[day % 5]} {PERIODS[period]} " + (
        MORNING_TIME if period == 0 else AFTERNOON_TIME
    )


@dataclass
class Laboratory:
    lab_id: str
    name: str
    capacity: int
    unavailable_slots: List[int] = field(default_factory=list)
    status: str = "正常"


@dataclass
class Teacher:
    teacher_id: str
    name: str
    unavailable_slots: List[int] = field(default_factory=list)
    subjects: str = "实验课"


@dataclass
class ClassGroup:
    class_id: str
    name: str
    size: int
    teacher_id: str
    required_sessions: int = 4
    preferred_slots: List[int] = field(default_factory=list)


@dataclass
class Request:
    request_id: str
    class_id: str
    teacher_id: str
    session_no: int
    preferred_slot: int = -1
    status: str = "待排课"


@dataclass
class ScheduledLesson:
    request_id: str
    class_id: str
    teacher_id: str
    lab_id: str
    slot: int


class Scheduler:
    def __init__(self, lab_count=30):
        self.labs = {}
        self.teachers = {}
        self.classes = {}
        self.requests = {}

        # 实验室占用矩阵：行表示20个半天时段，列表示实验室。
        self.external_lab = [[False] * lab_count for _ in range(SLOT_COUNT)]
        self.lab_used = [[False] * lab_count for _ in range(SLOT_COUNT)]

        # 教师占用矩阵：字典中的每位教师对应20个半天时段。
        self.external_teacher = {}
        self.teacher_used = {}

        # 班级占用矩阵：每个班级对应20个半天时段。
        self.class_used = {}

        self.schedule: List[ScheduledLesson] = []
        self.failures = []
        self.last_algorithm = ""
        self._id_counter = 1

    # --------------------------------------------------
    # 矩阵维护
    # --------------------------------------------------

    def _resize_lab_matrices(self):
        """使实验室占用矩阵列数与实验室数量一致。"""
        target = len(self.labs)
        for matrix in (self.external_lab, self.lab_used):
            for row in matrix:
                if len(row) < target:
                    row.extend([False] * (target - len(row)))
                elif len(row) > target:
                    del row[target:]

    def _rebuild_class_matrix(self, class_id):
        self.class_used[class_id] = [False] * SLOT_COUNT

    def rebuild_used_matrices(self):
        """根据当前课表重建本专业实验室、班级和教师占用矩阵。"""
        self.lab_used = [[False] * len(self.labs) for _ in range(SLOT_COUNT)]
        self.class_used = {
            cid: [False] * SLOT_COUNT for cid in self.classes
        }
        self.teacher_used = {
            tid: [False] * SLOT_COUNT for tid in self.teachers
        }

        lab_ids = list(self.labs)
        for lesson in self.schedule:
            if lesson.lab_id in self.labs and lesson.class_id in self.classes:
                lab_index = lab_ids.index(lesson.lab_id)
                self.lab_used[lesson.slot][lab_index] = True
                self.class_used[lesson.class_id][lesson.slot] = True
                if lesson.teacher_id in self.teacher_used:
                    self.teacher_used[lesson.teacher_id][lesson.slot] = True

    def _remove_schedule_for_request(self, request_id):
        self.schedule = [
            x for x in self.schedule if x.request_id != request_id
        ]
        self.rebuild_used_matrices()

    def _remove_schedule_for_class(self, class_id):
        self.schedule = [
            x for x in self.schedule if x.class_id != class_id
        ]
        self.rebuild_used_matrices()

    # --------------------------------------------------
    # 实验室 CRUD
    # --------------------------------------------------

    def add_lab(self, lab: Laboratory):
        if not lab.lab_id.strip():
            raise ValueError("实验室编号不能为空")
        if lab.lab_id in self.labs:
            raise ValueError("实验室编号已存在")
        if lab.capacity <= 0:
            raise ValueError("实验室容量必须大于0")
        self.labs[lab.lab_id] = lab
        self._resize_lab_matrices()

    def get_lab(self, lab_id):
        if lab_id not in self.labs:
            raise ValueError("实验室不存在")
        return self.labs[lab_id]

    def list_labs(self):
        return list(self.labs.values())

    def update_lab(self, lab_id, name=None, capacity=None,
                   status=None, unavailable_slots=None):
        lab = self.get_lab(lab_id)
        if name is not None:
            if not name.strip():
                raise ValueError("实验室名称不能为空")
            lab.name = name.strip()
        if capacity is not None:
            if capacity <= 0:
                raise ValueError("实验室容量必须大于0")
            lab.capacity = capacity
        if status is not None:
            lab.status = status
        if unavailable_slots is not None:
            self._validate_slots(unavailable_slots)
            lab.unavailable_slots = sorted(set(unavailable_slots))
            self.schedule = [
                x for x in self.schedule
                if not (x.lab_id == lab_id and x.slot in lab.unavailable_slots)
            ]
            self.rebuild_used_matrices()

    def delete_lab(self, lab_id):
        self.get_lab(lab_id)
        if any(x.lab_id == lab_id for x in self.schedule):
            raise ValueError("该实验室仍被当前课表使用，请先调整课表")

        # 删除前记录实验室顺序和对应矩阵列，避免列索引错位。
        old_ids = list(self.labs.keys())
        remove_index = old_ids.index(lab_id)
        old_external = self.external_lab
        old_used = self.lab_used

        del self.labs[lab_id]

        self.external_lab = [
            [value for col, value in enumerate(row) if col != remove_index]
            for row in old_external
        ]
        self.lab_used = [
            [value for col, value in enumerate(row) if col != remove_index]
            for row in old_used
        ]

    # --------------------------------------------------
    # 教师 CRUD
    # --------------------------------------------------

    def add_teacher(self, teacher: Teacher):
        if not teacher.teacher_id.strip():
            raise ValueError("教师编号不能为空")
        if teacher.teacher_id in self.teachers:
            raise ValueError("教师编号已存在")
        self.teachers[teacher.teacher_id] = teacher
        self.external_teacher[teacher.teacher_id] = [False] * SLOT_COUNT
        self.teacher_used[teacher.teacher_id] = [False] * SLOT_COUNT

    def get_teacher(self, teacher_id):
        if teacher_id not in self.teachers:
            raise ValueError("教师不存在")
        return self.teachers[teacher_id]

    def list_teachers(self):
        return list(self.teachers.values())

    def update_teacher(self, teacher_id, name=None, subjects=None,
                       unavailable_slots=None):
        teacher = self.get_teacher(teacher_id)
        if name is not None:
            if not name.strip():
                raise ValueError("教师姓名不能为空")
            teacher.name = name.strip()
        if subjects is not None:
            teacher.subjects = subjects
        if unavailable_slots is not None:
            self._validate_slots(unavailable_slots)
            teacher.unavailable_slots = sorted(set(unavailable_slots))
            row = [False] * SLOT_COUNT
            for slot in teacher.unavailable_slots:
                row[slot] = True
            self.external_teacher[teacher_id] = row
            self.schedule = [
                x for x in self.schedule
                if not (x.teacher_id == teacher_id and row[x.slot])
            ]
            self.rebuild_used_matrices()

    def delete_teacher(self, teacher_id):
        self.get_teacher(teacher_id)
        if any(g.teacher_id == teacher_id for g in self.classes.values()):
            raise ValueError("该教师仍负责班级，不能直接删除")
        if any(r.teacher_id == teacher_id for r in self.requests.values()):
            raise ValueError("该教师仍关联实验课申请，不能直接删除")
        del self.teachers[teacher_id]
        self.external_teacher.pop(teacher_id, None)
        self.teacher_used.pop(teacher_id, None)

    # --------------------------------------------------
    # 班级 CRUD
    # --------------------------------------------------

    def add_class(self, group: ClassGroup):
        if not group.class_id.strip():
            raise ValueError("班级编号不能为空")
        if group.class_id in self.classes:
            raise ValueError("班级编号已存在")
        if group.teacher_id not in self.teachers:
            raise ValueError("指导教师不存在")
        if group.size <= 0 or not 4 <= group.required_sessions <= 8:
            raise ValueError("人数必须大于0，实验次数必须为4～8次")
        self._validate_slots(group.preferred_slots)

        self.classes[group.class_id] = group
        self.class_used[group.class_id] = [False] * SLOT_COUNT

        for n in range(1, group.required_sessions + 1):
            rid = f"R{self._id_counter:04d}"
            self._id_counter += 1
            self.requests[rid] = Request(
                rid, group.class_id, group.teacher_id, n
            )

    def get_class(self, class_id):
        if class_id not in self.classes:
            raise ValueError("班级不存在")
        return self.classes[class_id]

    def list_classes(self):
        return list(self.classes.values())

    def update_class(self, class_id, name=None, size=None, teacher_id=None,
                     required_sessions=None, preferred_slots=None):
        g = self.get_class(class_id)

        if teacher_id is not None and teacher_id not in self.teachers:
            raise ValueError("指导教师不存在")
        if size is not None and size <= 0:
            raise ValueError("班级人数必须大于0")
        if required_sessions is not None and not 4 <= required_sessions <= 8:
            raise ValueError("实验次数必须为4～8次")
        if preferred_slots is not None:
            self._validate_slots(preferred_slots)

        if name is not None:
            if not name.strip():
                raise ValueError("班级名称不能为空")
            g.name = name.strip()
        if size is not None:
            g.size = size
        if teacher_id is not None:
            g.teacher_id = teacher_id
            for r in self.requests.values():
                if r.class_id == class_id:
                    r.teacher_id = teacher_id
        if preferred_slots is not None:
            g.preferred_slots = sorted(set(preferred_slots))

        if required_sessions is not None:
            g.required_sessions = required_sessions
            existing = sorted(
                [r for r in self.requests.values() if r.class_id == class_id],
                key=lambda x: x.session_no
            )
            while len(existing) > required_sessions:
                removed = existing.pop()
                self.requests.pop(removed.request_id, None)
                self.schedule = [
                    x for x in self.schedule
                    if x.request_id != removed.request_id
                ]
            while len(existing) < required_sessions:
                session_no = len(existing) + 1
                rid = f"R{self._id_counter:04d}"
                self._id_counter += 1
                request = Request(rid, class_id, g.teacher_id, session_no)
                self.requests[rid] = request
                existing.append(request)

        self._remove_schedule_for_class(class_id)

    def delete_class(self, class_id):
        self.get_class(class_id)
        self._remove_schedule_for_class(class_id)
        del self.classes[class_id]
        self.class_used.pop(class_id, None)
        for rid in list(self.requests):
            if self.requests[rid].class_id == class_id:
                del self.requests[rid]

    # --------------------------------------------------
    # 实验课申请 CRUD
    # --------------------------------------------------

    def add_request(self, class_id, teacher_id=None, preferred_slot=-1):
        group = self.get_class(class_id)
        tid = teacher_id or group.teacher_id
        if tid not in self.teachers:
            raise ValueError("指导教师不存在")
        existing = [
            r for r in self.requests.values() if r.class_id == class_id
        ]
        if len(existing) >= 8:
            raise ValueError("每班最多8次实验")
        if preferred_slot != -1:
            self._validate_slots([preferred_slot])
        rid = f"R{self._id_counter:04d}"
        self._id_counter += 1
        session_no = max([r.session_no for r in existing], default=0) + 1
        self.requests[rid] = Request(
            rid, class_id, tid, session_no, preferred_slot
        )
        group.required_sessions = len(existing) + 1
        return rid

    def get_request(self, request_id):
        if request_id not in self.requests:
            raise ValueError("实验课申请不存在")
        return self.requests[request_id]

    def list_requests(self):
        return list(self.requests.values())

    def update_request(self, request_id, teacher_id=None,
                       session_no=None, preferred_slot=None):
        request = self.get_request(request_id)
        if teacher_id is not None:
            if teacher_id not in self.teachers:
                raise ValueError("指导教师不存在")
            request.teacher_id = teacher_id
        if session_no is not None:
            if session_no <= 0:
                raise ValueError("实验次数序号必须大于0")
            request.session_no = session_no
        if preferred_slot is not None:
            if preferred_slot != -1:
                self._validate_slots([preferred_slot])
            request.preferred_slot = preferred_slot
        self._remove_schedule_for_request(request_id)

    def cancel_request(self, request_id):
        self.get_request(request_id)
        self._remove_schedule_for_request(request_id)
        request = self.requests.pop(request_id)
        group = self.classes.get(request.class_id)
        if group:
            remaining = [
                r for r in self.requests.values()
                if r.class_id == request.class_id
            ]
            group.required_sessions = len(remaining)

    # --------------------------------------------------
    # 占用情况管理
    # --------------------------------------------------

    @staticmethod
    def _validate_slots(slots):
        for slot in slots:
            if not isinstance(slot, int) or not 0 <= slot < SLOT_COUNT:
                raise ValueError("时段编号必须为0～19")

    def set_external_lab_occupancy(self, matrix):
        if len(matrix) != SLOT_COUNT or any(
            len(row) != len(self.labs) for row in matrix
        ):
            raise ValueError("外专业实验室占用矩阵维度不正确")
        self.external_lab = [list(row) for row in matrix]

    def set_teacher_external(self, teacher_id, slots):
        teacher = self.get_teacher(teacher_id)
        self._validate_slots(slots)
        row = [False] * SLOT_COUNT
        for slot in slots:
            row[slot] = True
        self.external_teacher[teacher_id] = row
        teacher.unavailable_slots = sorted(set(slots))
        self.schedule = [
            x for x in self.schedule
            if not (x.teacher_id == teacher_id and row[x.slot])
        ]
        self.rebuild_used_matrices()

    def set_lab_unavailable(self, lab_id, slots):
        lab = self.get_lab(lab_id)
        self._validate_slots(slots)
        lab.unavailable_slots = sorted(set(slots))
        self.schedule = [
            x for x in self.schedule
            if not (x.lab_id == lab_id and x.slot in lab.unavailable_slots)
        ]
        self.rebuild_used_matrices()

    def get_occupancy_matrices(self):
        """返回实验室、班级、教师占用矩阵，供界面展示或测试使用。"""
        self.rebuild_used_matrices()
        return {
            "实验室外部占用": self.external_lab,
            "实验室本专业占用": self.lab_used,
            "班级占用": self.class_used,
            "教师外部占用": self.external_teacher,
            "教师本专业占用": self.teacher_used
        }

    # --------------------------------------------------
    # 排课约束与算法
    # --------------------------------------------------

    def can_place(self, req, lab_id, slot, partial=None):
        if not 0 <= slot < SLOT_COUNT:
            return False, "时段编号无效"
        if lab_id not in self.labs:
            return False, "实验室不存在"
        if req.teacher_id not in self.teachers:
            return False, "指导教师不存在"

        group = self.classes[req.class_id]
        lab = self.labs[lab_id]
        current = self.schedule if partial is None else partial

        if lab.status != "正常":
            return False, "实验室当前状态不可用"
        if lab.capacity < group.size:
            return False, "实验室容量不足"
        if slot in lab.unavailable_slots:
            return False, "实验室临时不可用"

        lab_index = list(self.labs).index(lab_id)
        if self.external_lab[slot][lab_index]:
            return False, "实验室被其他专业占用"

        if slot in self.teachers[req.teacher_id].unavailable_slots:
            return False, "教师其他专业课程占用"
        if self.external_teacher.get(req.teacher_id, [False] * SLOT_COUNT)[slot]:
            return False, "教师其他专业课程占用"

        for lesson in current:
            if lesson.slot != slot:
                continue
            if lesson.lab_id == lab_id:
                return False, "实验室该时段已被占用"
            if lesson.class_id == req.class_id:
                return False, "班级该时段已有实验"
            if lesson.teacher_id == req.teacher_id:
                return False, "教师该时段已有实验"

        return True, "可安排"

    def candidates(self, req, partial=None):
        result = []
        for slot in range(SLOT_COUNT):
            for lab_id in self.labs:
                ok, _ = self.can_place(req, lab_id, slot, partial)
                if ok:
                    result.append((slot, lab_id))
        return result

    def _place(self, req, lab_id, slot, target):
        target.append(
            ScheduledLesson(
                req.request_id, req.class_id, req.teacher_id, lab_id, slot
            )
        )

    def _ordered_requests(self):
        return sorted(
            self.requests.values(),
            key=lambda r: (r.session_no, r.request_id)
        )

    def fcfs(self):
        self.schedule = []
        self.failures = []
        self.last_algorithm = "先到先服务贪心"
        start = time.perf_counter()

        for req in self._ordered_requests():
            placed = False
            last_reason = "两周内无满足全部约束的时段"
            preferred = req.preferred_slot
            slots = list(range(SLOT_COUNT))
            if preferred != -1:
                slots = [preferred] + [s for s in slots if s != preferred]

            for slot in slots:
                if placed:
                    break
                for lab_id in self.labs:
                    ok, reason = self.can_place(req, lab_id, slot)
                    if ok:
                        self._place(req, lab_id, slot, self.schedule)
                        placed = True
                        break
                    last_reason = reason

            if not placed:
                self.failures.append((req.request_id, last_reason))

        self.rebuild_used_matrices()
        return time.perf_counter() - start

    def _manual_insertion_sort(self, items, key_func):
        """自主实现插入排序。"""
        i = 1
        while i < len(items):
            current = items[i]
            j = i - 1
            while j >= 0 and key_func(items[j]) > key_func(current):
                items[j + 1] = items[j]
                j -= 1
            items[j + 1] = current
            i += 1
        return items

    def priority(self):
        self.schedule = []
        self.failures = []
        self.last_algorithm = "优先级排课（自主插入排序）"
        start = time.perf_counter()

        requests = self._ordered_requests()
        candidate_counts = {
            r.request_id: len(self.candidates(r)) for r in requests
        }

        def key(request):
            group = self.classes[request.class_id]
            return (
                candidate_counts[request.request_id],
                -group.size,
                request.session_no
            )

        self._manual_insertion_sort(requests, key)

        for req in requests:
            placed = False
            last_reason = "两周内无满足全部约束的时段"
            preferred = req.preferred_slot
            slots = list(range(SLOT_COUNT))
            if preferred != -1:
                slots = [preferred] + [s for s in slots if s != preferred]
            elif self.classes[req.class_id].preferred_slots:
                prefs = self.classes[req.class_id].preferred_slots
                slots = prefs + [s for s in slots if s not in prefs]

            for slot in slots:
                if placed:
                    break
                for lab_id in self.labs:
                    ok, reason = self.can_place(req, lab_id, slot)
                    if ok:
                        self._place(req, lab_id, slot, self.schedule)
                        placed = True
                        break
                    last_reason = reason

            if not placed:
                self.failures.append((req.request_id, last_reason))

        self.rebuild_used_matrices()
        return time.perf_counter() - start

    def backtracking_optimize(self, max_nodes=50000):
        """对未安排申请做递归回溯和剪枝，节点上限防止搜索过久。"""
        start = time.perf_counter()
        self.last_algorithm = "回溯优化"

        unscheduled_ids = [rid for rid, _ in self.failures]
        requests = [
            self.requests[rid] for rid in unscheduled_ids
            if rid in self.requests
        ]
        base = list(self.schedule)
        best = list(base)
        nodes = [0]

        def dfs(index, partial):
            nodes[0] += 1
            if nodes[0] > max_nodes:
                return
            if len(partial) + len(requests) - index <= len(best):
                return
            if index >= len(requests):
                if len(partial) > len(best):
                    best[:] = partial
                return

            req = requests[index]
            for slot, lab_id in self.candidates(req, partial):
                lesson = ScheduledLesson(
                    req.request_id, req.class_id, req.teacher_id, lab_id, slot
                )
                partial.append(lesson)
                dfs(index + 1, partial)
                partial.pop()

            # 当前申请无法安排时，跳过并继续搜索后续申请。
            dfs(index + 1, partial)

        dfs(0, list(base))
        self.schedule = best
        scheduled_ids = {x.request_id for x in self.schedule}
        self.failures = [
            (rid, "回溯优化后仍无可行资源")
            for rid in self.requests if rid not in scheduled_ids
        ]
        self.rebuild_used_matrices()
        return time.perf_counter() - start, nodes[0]

    def build_conflict_graph(self, storage="matrix"):
        """构建实验课申请冲突图。

        storage:
            matrix：邻接矩阵，空间复杂度 O(V^2)，适合顶点规模较小、
                    需要频繁判断任意两点是否相邻的场景。
            list：邻接表，空间复杂度 O(V+E)，适合冲突边较少的稀疏图。
        返回：(requests, graph)，requests[i] 对应图中顶点 i。
        """
        if storage not in ("matrix", "list"):
            raise ValueError("storage 必须为 'matrix' 或 'list'")

        requests = list(self.requests.values())
        n = len(requests)

        if storage == "matrix":
            graph = [[False] * n for _ in range(n)]
        else:
            graph = [[] for _ in range(n)]

        for i in range(n):
            for j in range(i + 1, n):
                a, b = requests[i], requests[j]

                # 同一班级不能同一时段上两项实验；
                # 同一教师不能同一时段指导两项实验。
                conflict = (
                    a.class_id == b.class_id
                    or a.teacher_id == b.teacher_id
                )

                if conflict:
                    if storage == "matrix":
                        graph[i][j] = True
                        graph[j][i] = True
                    else:
                        graph[i].append(j)
                        graph[j].append(i)

        return requests, graph

    @staticmethod
    def _graph_neighbors(graph, vertex, storage):
        """统一取得某个顶点的邻接顶点。"""
        if storage == "matrix":
            return [
                i for i, connected in enumerate(graph[vertex])
                if connected
            ]
        return graph[vertex]

    def graph_conflict_coloring(self, storage="matrix"):
        """使用指定图存储结构执行贪心图着色排课。

        每个顶点代表一项实验课申请，每种颜色代表一个半天时段。
        着色时优先处理冲突度较高的申请；同一顶点尝试多个可用颜色，
        并在每个时段内寻找满足容量、状态及占用约束的实验室。

        storage='matrix' 使用邻接矩阵；
        storage='list' 使用邻接表。
        返回：(运行时间, graph)，兼容原有 GUI 调用方式。
        """
        if storage not in ("matrix", "list"):
            raise ValueError("storage 必须为 'matrix' 或 'list'")

        start = time.perf_counter()
        requests, graph = self.build_conflict_graph(storage)
        n = len(requests)

        # 图算法每次从头排课，避免旧结果影响着色。
        self.schedule = []
        self.failures = []
        self.last_algorithm = (
            "邻接矩阵+贪心图着色"
            if storage == "matrix"
            else "邻接表+贪心图着色"
        )

        # 计算每个顶点的度数，并按度数从大到小自主选择顶点。
        degrees = [
            len(self._graph_neighbors(graph, i, storage))
            for i in range(n)
        ]
        order = list(range(n))

        # 自主实现选择排序，不依赖内置排序完成顶点次序安排。
        for i in range(n):
            max_index = i
            for j in range(i + 1, n):
                if degrees[order[j]] > degrees[order[max_index]]:
                    max_index = j
            order[i], order[max_index] = order[max_index], order[i]

        colors = [-1] * n

        for vertex in order:
            req = requests[vertex]

            # 已着色邻居所使用的时段不能再分配给当前顶点。
            forbidden = set()
            for neighbor in self._graph_neighbors(graph, vertex, storage):
                if colors[neighbor] != -1:
                    forbidden.add(colors[neighbor])

            # 将教师/班级期望时段放在前面，其余时段依次尝试。
            preferred = []
            if req.preferred_slot != -1:
                preferred.append(req.preferred_slot)
            else:
                preferred.extend(
                    self.classes[req.class_id].preferred_slots
                )

            slot_order = []
            for slot in preferred + list(range(SLOT_COUNT)):
                if (
                    0 <= slot < SLOT_COUNT
                    and slot not in slot_order
                    and slot not in forbidden
                ):
                    slot_order.append(slot)

            placed = False
            last_reason = "没有可用颜色/时段"

            # 不只尝试第一个颜色：若实验室资源不可用，继续尝试其他颜色。
            for slot in slot_order:
                for lab_id in self.labs:
                    ok, reason = self.can_place(
                        req, lab_id, slot, self.schedule
                    )
                    if ok:
                        colors[vertex] = slot
                        self._place(req, lab_id, slot, self.schedule)
                        placed = True
                        break
                    last_reason = reason
                if placed:
                    break

            if not placed:
                self.failures.append((req.request_id, last_reason))

        self.rebuild_used_matrices()
        return time.perf_counter() - start, graph

    def graph_conflict_coloring_matrix(self):
        """邻接矩阵版本图着色排课。"""
        return self.graph_conflict_coloring(storage="matrix")

    def graph_conflict_coloring_list(self):
        """邻接表版本图着色排课。"""
        return self.graph_conflict_coloring(storage="list")

    def compare_graph_structures(self):
        """在相同申请数据上分别运行邻接矩阵和邻接表版本并返回对比结果。

        注意：两个算法顺序执行，最终 self.schedule 保存邻接表版本结果。
        本方法用于课程设计实验对比，不应在生产排课流程中当作单次排课调用。
        """
        matrix_start = time.perf_counter()
        matrix_requests, matrix_graph = self.build_conflict_graph("matrix")
        matrix_build_time = time.perf_counter() - matrix_start

        matrix_edges = sum(
            1 for i in range(len(matrix_graph))
            for j in range(i + 1, len(matrix_graph))
            if matrix_graph[i][j]
        )

        list_start = time.perf_counter()
        list_requests, list_graph = self.build_conflict_graph("list")
        list_build_time = time.perf_counter() - list_start

        list_edges = sum(len(neighbors) for neighbors in list_graph) // 2

        # 分别执行两种图结构的着色排课，记录运行时间和安排数量。
        matrix_schedule_time, _ = self.graph_conflict_coloring("matrix")
        matrix_assigned = len(self.schedule)
        matrix_failures = len(self.failures)

        list_schedule_time, _ = self.graph_conflict_coloring("list")
        list_assigned = len(self.schedule)
        list_failures = len(self.failures)

        vertex_count = len(matrix_requests)
        edge_count = matrix_edges

        return {
            "顶点数": vertex_count,
            "边数": edge_count,
            "邻接矩阵": {
                "建图耗时": matrix_build_time,
                "着色排课耗时": matrix_schedule_time,
                "理论存储单元": vertex_count * vertex_count,
                "成功安排": matrix_assigned,
                "未安排": matrix_failures
            },
            "邻接表": {
                "建图耗时": list_build_time,
                "着色排课耗时": list_schedule_time,
                "理论存储单元": vertex_count + 2 * edge_count,
                "成功安排": list_assigned,
                "未安排": list_failures
            }
        }

    def detect_conflicts(self):
        errors = []
        for lesson in self.schedule:
            request = self.requests.get(lesson.request_id)
            if request is None:
                errors.append((lesson.request_id, "对应申请不存在"))
                continue
            others = [
                x for x in self.schedule
                if x.request_id != lesson.request_id
            ]
            ok, reason = self.can_place(
                request, lesson.lab_id, lesson.slot, others
            )
            if not ok:
                errors.append((lesson.request_id, reason))
        return errors

    # --------------------------------------------------
    # 查询、导出和 CSV 批量导入
    # --------------------------------------------------

    def query_by_class(self, class_id):
        return [x for x in self.schedule if x.class_id == class_id]

    def query_by_lab(self, lab_id):
        return [x for x in self.schedule if x.lab_id == lab_id]

    def query_by_teacher(self, teacher_id):
        return [x for x in self.schedule if x.teacher_id == teacher_id]

    def export_schedule_csv(self, path):
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow([
                "申请编号", "班级编号", "教师", "实验室",
                "时间段", "上午/下午时间"
            ])
            for lesson in self.schedule:
                writer.writerow([
                    lesson.request_id,
                    lesson.class_id,
                    self.teachers[lesson.teacher_id].name,
                    self.labs[lesson.lab_id].name,
                    slot_text(lesson.slot),
                    MORNING_TIME if lesson.slot % 2 == 0 else AFTERNOON_TIME
                ])

    def import_labs_csv(self, path):
        """CSV列：lab_id,name,capacity；可选status。"""
        count = 0
        with open(path, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                lab = Laboratory(
                    row["lab_id"].strip(),
                    row["name"].strip(),
                    int(row["capacity"]),
                    status=(row.get("status") or "正常").strip()
                )
                self.add_lab(lab)
                count += 1
        return count

    def import_teachers_csv(self, path):
        """CSV列：teacher_id,name；可选subjects。"""
        count = 0
        with open(path, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                teacher = Teacher(
                    row["teacher_id"].strip(),
                    row["name"].strip(),
                    subjects=(row.get("subjects") or "实验课").strip()
                )
                self.add_teacher(teacher)
                count += 1
        return count

    def import_classes_csv(self, path):
        """CSV列：class_id,name,size,teacher_id,required_sessions。"""
        count = 0
        with open(path, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                group = ClassGroup(
                    row["class_id"].strip(),
                    row["name"].strip(),
                    int(row["size"]),
                    row["teacher_id"].strip(),
                    int(row.get("required_sessions") or 4)
                )
                self.add_class(group)
                count += 1
        return count

    def import_requests_csv(self, path):
        """CSV列：request_id,class_id,teacher_id,session_no；可选preferred_slot。"""
        count = 0
        with open(path, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                rid = row["request_id"].strip()
                if rid in self.requests:
                    raise ValueError(f"申请编号重复：{rid}")
                cid = row["class_id"].strip()
                tid = row["teacher_id"].strip()
                if cid not in self.classes:
                    raise ValueError(f"班级不存在：{cid}")
                if tid not in self.teachers:
                    raise ValueError(f"教师不存在：{tid}")
                preferred = row.get("preferred_slot")
                preferred_slot = int(preferred) if preferred not in (None, "") else -1
                if preferred_slot != -1:
                    self._validate_slots([preferred_slot])
                request = Request(
                    rid, cid, tid, int(row["session_no"]), preferred_slot
                )
                self.requests[rid] = request
                self._id_counter += 1
                count += 1
        return count

    # --------------------------------------------------
    # 统计指标
    # --------------------------------------------------

    def metrics(self):
        total = len(self.requests)
        assigned = len(self.schedule)
        complete_classes = 0

        for cid, group in self.classes.items():
            count = sum(1 for x in self.schedule if x.class_id == cid)
            if count >= group.required_sessions:
                complete_classes += 1

        preferred_total = 0
        preferred_hit = 0
        for lesson in self.schedule:
            request = self.requests.get(lesson.request_id)
            preferred = request.preferred_slot if request else -1
            if preferred != -1:
                preferred_total += 1
                if lesson.slot == preferred:
                    preferred_hit += 1
            else:
                prefs = self.classes[lesson.class_id].preferred_slots
                if prefs:
                    preferred_total += 1
                    if lesson.slot in prefs:
                        preferred_hit += 1

        seat_total = 0
        seat_used = 0
        for lesson in self.schedule:
            seat_total += self.labs[lesson.lab_id].capacity
            seat_used += self.classes[lesson.class_id].size

        return {
            "申请满足率": assigned / total if total else 0,
            "班级完成率": (
                complete_classes / len(self.classes) if self.classes else 0
            ),
            "教师期望时段达成率": (
                preferred_hit / preferred_total if preferred_total else 0
            ),
            "实验室座位利用率": seat_used / seat_total if seat_total else 0,
            "成功安排": assigned,
            "申请总数": total,
            "完成班级": complete_classes
        }


def build_demo(seed=20261207, class_count=10, lab_count=30,
               conflict="medium"):
    """生成可复现测试环境。"""
    state = [seed]

    def rnd(n):
        state[0] = (
            state[0] * 1103515245 + 12345
        ) % 2147483648
        return state[0] % n

    scheduler = Scheduler(lab_count=lab_count)

    for i in range(lab_count):
        capacity = 35 + rnd(6)
        scheduler.add_lab(
            Laboratory(
                f"L{i + 1:02d}",
                f"实验室{i + 1:02d}",
                capacity
            )
        )

    actual_teacher_names = [
        "徐老师", "张老师", "杨老师", "蒋老师", "樊老师",
        "高老师", "焦老师", "李老师", "窦老师", "陈老师"
    ]

    name_counts = {}
    for i in range(class_count):
        display_name = (
            actual_teacher_names[i]
            if i < len(actual_teacher_names)
            else f"模拟教师{i + 1}老师"
        )
        surname = display_name[0]
        name_counts[surname] = name_counts.get(surname, 0) + 1
        suffix = (
            chr(ord("a") + name_counts[surname] - 1)
            if name_counts[surname] > 1 else ""
        )
        teacher_id = f"T{i + 1:02d}"
        scheduler.add_teacher(
            Teacher(teacher_id, surname + "老师" + suffix)
        )

    for i in range(class_count):
        class_id = f"B2404{10 + i:02d}"
        teacher_id = f"T{i + 1:02d}"
        size = 32 + rnd(4)
        sessions = 4 + rnd(5)

        if conflict == "low":
            pool = list(range(20))
        elif conflict == "medium":
            pool = list(range(12))
        else:
            pool = list(range(7))

        preferred = []
        for _ in range(3):
            slot = pool[rnd(len(pool))]
            if slot not in preferred:
                preferred.append(slot)

        scheduler.add_class(
            ClassGroup(
                class_id, class_id, size, teacher_id, sessions, preferred
            )
        )

    # 其他专业实验室占用：每个时段随机占用若干实验室。
    for slot in range(SLOT_COUNT):
        if conflict == "low":
            count = 2 + rnd(2)
        elif conflict == "medium":
            count = 3 + rnd(3)
        else:
            count = 4 + rnd(3)

        chosen = []
        while len(chosen) < min(count, lab_count):
            index = rnd(lab_count)
            if index not in chosen:
                chosen.append(index)

        for index in chosen:
            scheduler.external_lab[slot][index] = True

    # 教师其他专业课程占用。
    rate = {"low": 10, "medium": 25, "high": 40}.get(conflict)
    if rate is None:
        raise ValueError("冲突等级必须为 low、medium 或 high")

    for teacher_id in scheduler.teachers:
        unavailable = []
        for slot in range(SLOT_COUNT):
            if rnd(100) < rate:
                unavailable.append(slot)
        scheduler.set_teacher_external(teacher_id, unavailable)

    return scheduler
