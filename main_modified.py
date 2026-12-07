import sys

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QTableWidget, QTableWidgetItem, QMessageBox,
    QTabWidget, QFormLayout, QLineEdit, QSpinBox, QFileDialog, QGroupBox,
    QDialog, QDialogButtonBox
)

from PySide6.QtCore import Qt

from scheduler import build_demo, slot_text, ClassGroup, Laboratory, Teacher
from database import Database


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("实验室智能排课系统（10班级版）")
        self.resize(1250, 780)
        self.s = build_demo(class_count=10, lab_count=30, conflict="medium")

        # 初始化数据库
        self.db = Database()

        # 首次运行时，将默认实验室写入数据库
        if not self.db.get_laboratories():
            for lab in self.s.labs.values():
                self.db.add_laboratory(
                    lab.lab_id, lab.name, lab.capacity
                )

        # 将数据库中的实验室加载到排课数据结构
        self.sync_laboratories_from_database()

        self._build_ui()
        self.refresh_all()

    def sync_laboratories_from_database(self):
        """将数据库实验室信息同步到排课系统，并同步实验室占用矩阵。"""
        rows = self.db.get_laboratories()

        old_lab_ids = list(self.s.labs.keys())
        old_external = self.s.external_lab

        new_labs = {}
        for lab_id, name, capacity, status in rows:
            new_labs[lab_id] = Laboratory(lab_id, name, capacity)

        # 按数据库中的实验室顺序重建占用矩阵。
        # 原有实验室保留占用状态，新实验室默认所有时段均未被占用。
        new_external = []
        for old_row in old_external:
            new_row = []
            for lab_id in new_labs:
                if lab_id in old_lab_ids:
                    old_index = old_lab_ids.index(lab_id)
                    new_row.append(
                        old_row[old_index] if old_index < len(old_row) else 0
                    )
                else:
                    new_row.append(0)
            new_external.append(new_row)

        self.s.labs = new_labs
        self.s.external_lab = new_external

    def _build_ui(self):
        root = QWidget()
        layout = QVBoxLayout(root)

        title = QLabel("实验室智能排课系统")
        title.setStyleSheet(
            "font-size:24px;font-weight:bold;color:#245A86;padding:8px"
        )
        layout.addWidget(title)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._schedule_tab(), "智能排课")
        self.tabs.addTab(self._class_tab(), "班级管理")
        self.tabs.addTab(self._resource_tab(), "资源管理")
        self.tabs.addTab(self._query_tab(), "课表查询")

        layout.addWidget(self.tabs)
        self.setCentralWidget(root)

    def _schedule_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)

        box = QGroupBox("排课实验配置")
        form = QFormLayout(box)

        self.conflict = QComboBox()
        self.conflict.addItems(["低冲突", "中冲突", "高冲突"])

        self.seed = QSpinBox()
        self.seed.setRange(1, 999999999)
        self.seed.setValue(20261207)

        form.addRow("冲突场景：", self.conflict)
        form.addRow("随机种子：", self.seed)
        v.addWidget(box)

        # 第一行：常用排课算法
        row = QHBoxLayout()
        for label, fn in [
            ("重新生成测试数据", self.regenerate),
            ("先到先服务（贪心）排课", self.run_fcfs),
            ("优先级排课", self.run_priority),
            ("回溯优化", self.run_backtrack)
        ]:
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        v.addLayout(row)

        # 第二行：冲突图两种存储结构及对比实验
        graph_row = QHBoxLayout()
        for label, fn in [
            ("邻接矩阵排课", self.run_graph_matrix),
            ("邻接表排课", self.run_graph_list),
            ("图结构对比实验", self.compare_graph_structures),
            ("冲突检测", self.check_conflicts),
            ("导出CSV", self.export)
        ]:
            b = QPushButton(label)
            b.clicked.connect(fn)
            graph_row.addWidget(b)
        v.addLayout(graph_row)

        self.summary = QLabel("尚未排课")
        self.summary.setStyleSheet("""
            QLabel {
                color: #243B53;
                background-color: #E8F1FA;
                padding: 12px;
                border: 1px solid #C5D6E8;
                border-radius: 6px;
                font-size: 14px;
                font-weight: bold;
            }
        """)
        v.addWidget(self.summary)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["申请编号", "班级", "指导教师", "实验室", "时间"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        v.addWidget(self.table)

        self.fail_label = QLabel("未成功申请：无")
        v.addWidget(self.fail_label)

        return w

    def _class_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)

        self.class_table = QTableWidget(0, 5)
        self.class_table.setHorizontalHeaderLabels(
            ["班级编号", "班级名称", "人数", "指导教师", "实验次数"]
        )
        v.addWidget(self.class_table)

        formw = QWidget()
        form = QFormLayout(formw)

        self.cid = QLineEdit()
        self.cname = QLineEdit()
        self.csize = QSpinBox()
        self.csize.setRange(1, 200)
        self.cteacher = QComboBox()
        self.csessions = QSpinBox()
        self.csessions.setRange(4, 8)

        form.addRow("班级编号", self.cid)
        form.addRow("班级名称", self.cname)
        form.addRow("人数", self.csize)
        form.addRow("指导教师", self.cteacher)
        form.addRow("实验次数", self.csessions)
        v.addWidget(formw)

        row = QHBoxLayout()
        for label, fn in [
            ("新增班级", self.add_class),
            ("修改选中班级", self.edit_class),
            ("删除选中班级", self.delete_class),
            ("CSV导入班级", self.import_classes)
        ]:
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)

        v.addLayout(row)
        self.class_table.cellClicked.connect(self.load_class_row)

        return w

    def _resource_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)

        v.addWidget(QLabel("实验室资源管理"))

        self.resource_table = QTableWidget(0, 4)
        self.resource_table.setHorizontalHeaderLabels(
            ["实验室编号", "实验室名称", "容量", "状态"]
        )
        self.resource_table.horizontalHeader().setStretchLastSection(True)
        v.addWidget(self.resource_table)

        # 实验室操作按钮
        row = QHBoxLayout()
        for label, fn in [
            ("新增实验室", self.add_laboratory),
            ("修改选中实验室", self.edit_laboratory),
            ("删除选中实验室", self.delete_laboratory),
            ("刷新列表", self.refresh_resources)
        ]:
            btn = QPushButton(label)
            btn.clicked.connect(fn)
            row.addWidget(btn)

        v.addLayout(row)

        self.teacher_table = QTableWidget(0, 3)
        self.teacher_table.setHorizontalHeaderLabels(
            ["教师编号", "教师姓名", "其他专业占用时段数"]
        )

        v.addWidget(QLabel("教师资源及其他专业课程占用"))
        v.addWidget(self.teacher_table)

        return w

    def _query_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)

        row = QHBoxLayout()
        self.query_type = QComboBox()
        self.query_type.addItems(["按班级", "按实验室", "按教师"])

        self.query_value = QComboBox()
        b = QPushButton("查询")
        b.clicked.connect(self.query)

        row.addWidget(self.query_type)
        row.addWidget(self.query_value)
        row.addWidget(b)
        v.addLayout(row)

        self.query_table = QTableWidget(0, 5)
        self.query_table.setHorizontalHeaderLabels(
            ["申请编号", "班级", "教师", "实验室", "时间"]
        )
        v.addWidget(self.query_table)

        self.query_type.currentIndexChanged.connect(
            self.refresh_query_values
        )

        return w

    def refresh_all(self):
        self.refresh_classes()
        self.refresh_resources()
        self.refresh_query_values()
        self.refresh_schedule()

    def refresh_classes(self):
        self.class_table.setRowCount(len(self.s.classes))

        for r, g in enumerate(self.s.classes.values()):
            vals = [
                g.class_id,
                g.name,
                str(g.size),
                self.s.teachers[g.teacher_id].name,
                str(g.required_sessions)
            ]
            for c, val in enumerate(vals):
                self.class_table.setItem(r, c, QTableWidgetItem(val))

        self.cteacher.clear()
        for tid, t in self.s.teachers.items():
            self.cteacher.addItem(t.name, tid)

    def laboratory_dialog(self, title, initial=None):
        """弹出实验室信息输入窗口。"""
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.resize(350, 220)

        form = QFormLayout(dialog)

        lab_id_input = QLineEdit()
        name_input = QLineEdit()

        capacity_input = QSpinBox()
        capacity_input.setRange(1, 500)

        status_input = QComboBox()
        status_input.addItems(["正常", "维护中", "停用"])

        if initial:
            lab_id_input.setText(initial[0])
            lab_id_input.setReadOnly(True)
            name_input.setText(initial[1])
            capacity_input.setValue(int(initial[2]))
            status_input.setCurrentText(initial[3])
        else:
            capacity_input.setValue(40)

        form.addRow("实验室编号：", lab_id_input)
        form.addRow("实验室名称：", name_input)
        form.addRow("实验室容量：", capacity_input)
        form.addRow("实验室状态：", status_input)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            lab_id = lab_id_input.text().strip()
            name = name_input.text().strip()

            if not lab_id or not name:
                QMessageBox.warning(
                    self, "输入错误", "编号和名称不能为空！"
                )
                return None

            return (
                lab_id,
                name,
                capacity_input.value(),
                status_input.currentText()
            )

        return None

    def add_laboratory(self):
        """新增实验室。"""
        values = self.laboratory_dialog("新增实验室")
        if not values:
            return

        lab_id, name, capacity, status = values

        if lab_id in self.s.labs:
            QMessageBox.warning(
                self, "新增失败", "实验室编号已经存在！"
            )
            return

        success, message = self.db.add_laboratory(
            lab_id, name, capacity, status
        )
        if not success:
            QMessageBox.warning(self, "新增失败", message)
            return

        self.sync_laboratories_from_database()
        self.refresh_all()
        QMessageBox.information(self, "操作成功", message)

    def edit_laboratory(self):
        """修改选中的实验室。"""
        row = self.resource_table.currentRow()
        if row < 0:
            QMessageBox.warning(
                self, "提示", "请先选择一个实验室！"
            )
            return

        lab_id = self.resource_table.item(row, 0).text()
        initial = (
            lab_id,
            self.resource_table.item(row, 1).text(),
            self.resource_table.item(row, 2).text(),
            self.resource_table.item(row, 3).text()
        )

        values = self.laboratory_dialog("修改实验室", initial)
        if not values:
            return

        _, name, capacity, status = values

        success, message = self.db.update_laboratory(
            lab_id, name, capacity, status
        )
        if not success:
            QMessageBox.warning(self, "修改失败", message)
            return

        self.sync_laboratories_from_database()
        self.refresh_all()
        QMessageBox.information(self, "操作成功", message)

    def delete_laboratory(self):
        """删除选中的实验室。"""
        row = self.resource_table.currentRow()
        if row < 0:
            QMessageBox.warning(
                self, "提示", "请先选择一个实验室！"
            )
            return

        lab_id = self.resource_table.item(row, 0).text()

        # 已经出现在当前课表中的实验室不能直接删除
        if any(x.lab_id == lab_id for x in self.s.schedule):
            QMessageBox.warning(
                self,
                "删除失败",
                "该实验室已经被当前排课结果使用，请先重新排课或调整课表！"
            )
            return

        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确定要删除实验室 {lab_id} 吗？",
            QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        success, message = self.db.delete_laboratory(lab_id)
        if not success:
            QMessageBox.warning(self, "删除失败", message)
            return

        self.sync_laboratories_from_database()
        self.refresh_all()
        QMessageBox.information(self, "操作成功", message)

    def refresh_resources(self):
        """从数据库读取实验室，同时刷新教师资源。"""
        laboratories = self.db.get_laboratories()
        self.resource_table.setRowCount(len(laboratories))

        for r, lab in enumerate(laboratories):
            for c, val in enumerate(lab):
                self.resource_table.setItem(
                    r, c, QTableWidgetItem(str(val))
                )

        self.teacher_table.setRowCount(len(self.s.teachers))
        for r, (tid, t) in enumerate(self.s.teachers.items()):
            vals = [
                tid,
                t.name,
                str(sum(self.s.external_teacher[tid]))
            ]
            for c, val in enumerate(vals):
                self.teacher_table.setItem(
                    r, c, QTableWidgetItem(str(val))
                )

    def refresh_query_values(self):
        self.query_value.clear()
        typ = self.query_type.currentText()

        source = (
            self.s.classes if typ == "按班级"
            else self.s.labs if typ == "按实验室"
            else self.s.teachers
        )

        for key, val in source.items():
            self.query_value.addItem(getattr(val, "name", key), key)

    def refresh_schedule(self):
        self.table.setRowCount(len(self.s.schedule))

        for r, x in enumerate(self.s.schedule):
            vals = [
                x.request_id,
                x.class_id,
                self.s.teachers[x.teacher_id].name,
                self.s.labs[x.lab_id].name,
                slot_text(x.slot)
            ]
            for c, val in enumerate(vals):
                self.table.setItem(r, c, QTableWidgetItem(val))

        self.fail_label.setText(
            "未成功申请：" +
            (
                "；".join(
                    f"{rid}：{reason}" for rid, reason in self.s.failures
                )
                if self.s.failures else "无"
            )
        )

        m = self.s.metrics()
        self.summary.setText(
            f"算法：{self.s.last_algorithm or '尚未运行'}    "
            f"申请满足率：{m['申请满足率']:.1%}    "
            f"班级完成率：{m['班级完成率']:.1%}    "
            f"座位利用率：{m['实验室座位利用率']:.1%}    "
            f"成功：{m['成功安排']}/{m['申请总数']}"
        )

    def regenerate(self):
        level = {
            "低冲突": "low",
            "中冲突": "medium",
            "高冲突": "high"
        }[self.conflict.currentText()]

        self.s = build_demo(
            seed=self.seed.value(),
            class_count=10,
            lab_count=30,
            conflict=level
        )

        # 重新生成测试数据后，仍然使用数据库中管理的实验室信息
        self.sync_laboratories_from_database()
        self.refresh_all()

    def run_fcfs(self):
        self.s.fcfs()
        self.refresh_schedule()

    def run_priority(self):
        self.s.priority()
        self.refresh_schedule()

    def run_backtrack(self):
        if not self.s.failures:
            self.s.fcfs()

        elapsed, nodes = self.s.backtracking_optimize()
        self.refresh_schedule()

        QMessageBox.information(
            self,
            "回溯优化",
            f"搜索节点：{nodes}\n耗时：{elapsed:.4f}秒"
        )

    def run_graph_matrix(self):
        """使用邻接矩阵构建冲突图并完成排课。"""
        elapsed, graph = self.s.graph_conflict_coloring_matrix()
        self.refresh_schedule()

        vertex_count = len(graph)
        edge_count = sum(
            1 for i in range(vertex_count)
            for j in range(i + 1, vertex_count)
            if graph[i][j]
        )
        QMessageBox.information(
            self,
            "邻接矩阵排课",
            f"图存储结构：邻接矩阵\n"
            f"顶点数：{vertex_count}\n"
            f"冲突边数：{edge_count}\n"
            f"矩阵规模：{vertex_count} × {vertex_count}\n"
            f"排课成功：{len(self.s.schedule)}\n"
            f"未安排：{len(self.s.failures)}\n"
            f"运行耗时：{elapsed:.6f} 秒"
        )

    def run_graph_list(self):
        """使用邻接表构建冲突图并完成排课。"""
        elapsed, graph = self.s.graph_conflict_coloring_list()
        self.refresh_schedule()

        vertex_count = len(graph)
        edge_count = sum(len(neighbors) for neighbors in graph) // 2
        storage_units = vertex_count + 2 * edge_count
        QMessageBox.information(
            self,
            "邻接表排课",
            f"图存储结构：邻接表\n"
            f"顶点数：{vertex_count}\n"
            f"冲突边数：{edge_count}\n"
            f"理论存储单元：{storage_units}\n"
            f"排课成功：{len(self.s.schedule)}\n"
            f"未安排：{len(self.s.failures)}\n"
            f"运行耗时：{elapsed:.6f} 秒"
        )

    def compare_graph_structures(self):
        """对比邻接矩阵和邻接表的建图、排课时间及空间开销。"""
        result = self.s.compare_graph_structures()
        self.refresh_schedule()

        matrix = result["邻接矩阵"]
        adj_list = result["邻接表"]
        message = (
            f"冲突图规模：{result['顶点数']} 个顶点，"
            f"{result['边数']} 条冲突边\n\n"
            f"【邻接矩阵】\n"
            f"建图耗时：{matrix['建图耗时']:.6f} 秒\n"
            f"着色排课耗时：{matrix['着色排课耗时']:.6f} 秒\n"
            f"理论存储单元：{matrix['理论存储单元']}\n"
            f"成功安排：{matrix['成功安排']}，未安排：{matrix['未安排']}\n\n"
            f"【邻接表】\n"
            f"建图耗时：{adj_list['建图耗时']:.6f} 秒\n"
            f"着色排课耗时：{adj_list['着色排课耗时']:.6f} 秒\n"
            f"理论存储单元：{adj_list['理论存储单元']}\n"
            f"成功安排：{adj_list['成功安排']}，未安排：{adj_list['未安排']}\n\n"
            "提示：对比实验结束后，课表显示的是邻接表版本的排课结果。"
        )
        QMessageBox.information(self, "图存储结构对比实验", message)

    def check_conflicts(self):
        errors = self.s.detect_conflicts()
        QMessageBox.information(
            self,
            "冲突检测",
            "未发现冲突。" if not errors else str(errors)
        )

    def export(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "导出课表", "schedule.csv", "CSV文件 (*.csv)"
        )
        if path:
            self.s.export_schedule_csv(path)
            QMessageBox.information(self, "导出", "导出成功")

    def load_class_row(self, row, col):
        self.cid.setText(self.class_table.item(row, 0).text())
        self.cname.setText(self.class_table.item(row, 1).text())
        self.csize.setValue(
            int(self.class_table.item(row, 2).text())
        )
        self.csessions.setValue(
            int(self.class_table.item(row, 4).text())
        )

        tid = list(self.s.teachers)[row % len(self.s.teachers)]
        self.cteacher.setCurrentIndex(
            max(0, self.cteacher.findData(tid))
        )

    def add_class(self):
        try:
            self.s.add_class(
                ClassGroup(
                    self.cid.text(),
                    self.cname.text(),
                    self.csize.value(),
                    self.cteacher.currentData(),
                    self.csessions.value()
                )
            )
            self.refresh_all()
        except Exception as e:
            QMessageBox.warning(self, "新增失败", str(e))

    def edit_class(self):
        cid = self.cid.text()
        try:
            self.s.update_class(
                cid,
                self.cname.text(),
                self.csize.value(),
                self.cteacher.currentData(),
                self.csessions.value()
            )
            self.refresh_all()
        except Exception as e:
            QMessageBox.warning(self, "修改失败", str(e))

    def delete_class(self):
        cid = self.cid.text()
        try:
            self.s.delete_class(cid)
            self.refresh_all()
        except Exception as e:
            QMessageBox.warning(self, "删除失败", str(e))

    def import_classes(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择班级CSV", "", "CSV文件 (*.csv)"
        )
        if path:
            try:
                self.s.import_classes_csv(path)
                self.refresh_all()
            except Exception as e:
                QMessageBox.warning(self, "导入失败", str(e))

    def query(self):
        key = self.query_value.currentData()
        typ = self.query_type.currentText()

        rows = (
            self.s.query_by_class(key) if typ == "按班级"
            else self.s.query_by_lab(key) if typ == "按实验室"
            else self.s.query_by_teacher(key)
        )

        self.query_table.setRowCount(len(rows))
        for r, x in enumerate(rows):
            vals = [
                x.request_id,
                x.class_id,
                self.s.teachers[x.teacher_id].name,
                self.s.labs[x.lab_id].name,
                slot_text(x.slot)
            ]
            for c, val in enumerate(vals):
                self.query_table.setItem(r, c, QTableWidgetItem(val))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())
