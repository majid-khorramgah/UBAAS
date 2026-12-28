"""Reviewed geometry correction plus non-authoritative interpolation preview."""
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QPen,QColor
from PySide6.QtWidgets import QWidget,QVBoxLayout,QPushButton,QLabel,QGraphicsRectItem
from src.services.bounding_box_service import BoundingBoxService
from src.services.revision_service import RevisionService
from src.services.geometry_review_service import propose, accept, preview_batch, accept_batch
from PySide6.QtWidgets import QCheckBox,QSpinBox,QComboBox,QInputDialog,QMenu,QScrollArea,QDoubleSpinBox,QFrame,QHBoxLayout

def interpolation(factory,scope,tid,frame,max_gap=20):
    p=propose(factory,scope,tid,frame,max_gap)
    return p.coordinates,p.left,p.right

class KeyframePanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.preview_item=None;self.proposal=None;self.point_item=None
        layout=QVBoxLayout(self);self.info=QLabel("Select a track and frame");self.info.setWordWrap(True);layout.addWidget(self.info)
        self.gap=QSpinBox();self.gap.setRange(1,1000000000);self.gap.setValue(20)
        self.gap.setPrefix("Maximum gap (frames): ");layout.addWidget(self.gap)
        self.units=QComboBox();self.units.addItem("Gap in frames","frames");self.units.addItem("Gap in seconds","seconds");layout.addWidget(self.units)
        self.seconds=QDoubleSpinBox();self.seconds.setRange(0.001,1000000);self.seconds.setDecimals(3);self.seconds.setValue(2);self.seconds.setPrefix("Maximum gap (s): ");layout.addWidget(self.seconds);self.seconds.hide()
        self.units.currentIndexChanged.connect(lambda _: (self.gap.setVisible(self.units.currentData()=="frames"),self.seconds.setVisible(self.units.currentData()=="seconds")))
        self.unlimited=QCheckBox("Unlimited bracketed gap");layout.addWidget(self.unlimited)
        self.method=QComboBox()
        self.method.addItem("Linear (constant interpolation)", "linear")
        self.method.addItem("Smoothstep (ease in/out, assumption only)", "smoothstep")
        layout.addWidget(self.method)
        self.live=QCheckBox("Live preview on frame change");layout.addWidget(self.live)
        self.direct=QCheckBox("Click observed box to load for editing");layout.addWidget(self.direct)
        self.direct.toggled.connect(lambda checked:setattr(window.viewer.surface,"edit_observed_enabled",checked))
        window.viewer.surface.observed_box_picked.connect(lambda tid:window.guarded(lambda:self.pick_observed(tid)))
        self.pair=QCheckBox("Accept derived centre together with box");self.pair.setChecked(True);layout.addWidget(self.pair)
        for label,handler in (("Load observed box",self.load),("Correct observed box",lambda:self.change("correct")),
                ("Delete interior box",lambda:self.change("delete")),("Restore interior box",lambda:self.change("restore")),
                ("Undo box revision",lambda:self.change("undo")),("Redo box revision",lambda:self.change("redo")),
                ("Preview interpolation (not data)",self.preview),
                ("Edit proposed box",self.edit_proposal),("Accept proposal",self.accept),
                ("Reject proposal",self.reject),("Accept point only (verified)",self.accept_point),("Accept & next frame",lambda:self.accept(True)),
                ("Batch preview and review",self.batch_review),("Box history",self.history),("Compare box revisions",self.compare_history)):
            b=QPushButton(label);layout.addWidget(b);b.clicked.connect(lambda _,f=handler:window.guarded(f))
        window.frame_changed.connect(self.on_frame);window.scope_changed.connect(self.clear);window.research_changed.connect(self.clear)
        window.viewer.surface.draft_changed.connect(self.update_point)
        window.viewer.surface.draft_moving.connect(self.update_point)
        surface=window.viewer.surface
        self.floating=QFrame(surface.viewport());self.floating.setFrameShape(QFrame.StyledPanel);self.floating.setAutoFillBackground(True)
        tools=QHBoxLayout(self.floating);tools.setContentsMargins(3,3,3,3)
        for label,handler in (("Accept",self.accept),("Edit",self.edit_proposal),("Reject",self.reject)):
            b=QPushButton(label);tools.addWidget(b);b.clicked.connect(lambda _,f=handler:window.guarded(f))
        self.floating.hide()
        surface.view_changed.connect(self.position_tools);surface.horizontalScrollBar().valueChanged.connect(self.position_tools);surface.verticalScrollBar().valueChanged.connect(self.position_tools)
    def max_gap(self,scope):
        from src.annotation.interpolation_gap import max_gap_frames
        return max_gap_frames(self.units.currentData(),self.gap.value(),self.seconds.value(),scope.fps,self.unlimited.isChecked())
    def position_tools(self,*_):
        surface=self.window.viewer.surface
        if self.proposal is None or surface.draft is None or not surface.draft_item.isVisible():self.floating.hide();return
        rect=surface.mapFromScene(surface.draft_item.rect()).boundingRect()
        if not surface.viewport().rect().intersects(rect):self.floating.hide();return
        self.floating.adjustSize()
        self.floating.move(max(0,min(rect.left(),surface.viewport().width()-self.floating.width())),max(0,min(rect.bottom()+5,surface.viewport().height()-self.floating.height())))
        self.floating.show();self.floating.raise_()

    def on_frame(self):
        self.clear()
        if self.live.isChecked() and self.window.workspace.state.frame_ready:
            try:self.preview(pause=False)
            except ValueError:pass
            except Exception:self.info.setText("Preview unavailable; check current track")
    def clear(self):
        was_proposal=self.proposal is not None;self.proposal=None
        self.floating.hide()
        if was_proposal:self.window.viewer.surface.clear_draft()
        if self.point_item is not None:
            self.window.viewer.surface.scene().removeItem(self.point_item);self.point_item=None
        if self.preview_item is not None:
            self.window.viewer.surface.scene().removeItem(self.preview_item);self.preview_item=None
        self.info.setText("Select a track and frame")
    def target(self):
        ctx=self.window.workspace.capture_context();record=self.window.tracks.selected()
        boxes=BoundingBoxService(self.window.db()).list_boxes(ctx.scope.project_id,ctx.scope.video_id,record.track.track_id,include_deleted=True,after_frame=ctx.frame_index-1,limit=1)
        if not boxes or boxes[0].frame_number!=ctx.frame_index:raise ValueError("No persistent geometry here")
        return ctx,record,boxes[0]
    def pick_observed(self,tid):
        if self.proposal is not None:raise ValueError("Accept or reject existing proposal first")
        self.window.viewer.pause();self.window.tracks.pick(tid);self.load()
    def load(self):
        self.window.viewer.pause()
        _,_,box=self.target()
        if not box.is_active:raise ValueError("Restore deleted box first")
        self.clear()
        self.window.viewer.surface.set_draw_mode(True)
        self.window.viewer.surface.set_draft(box.coordinates[:2],box.coordinates[2:])
    def change(self,op):
        self.window.viewer.pause();ctx,r,b=self.target()
        if op!="correct" and ctx.frame_index in (r.first_frame,r.last_observed_frame):
            raise ValueError("Capture boundary geometry is protected")
        key=ctx.scope.project_id,ctx.scope.video_id,r.track.track_id,b.box_id
        reason,ok=QInputDialog.getText(self,"Confirm geometry revision",f"{op.title()} frame {ctx.frame_index}: evidence/reason")
        if not ok:return
        self.window.workspace.require_current(ctx)
        options=dict(operation=op,expected_revision=b.revision,confirmed=True,reviewer_id=self.window.scope_panel.actor(),reason=reason)
        if op in ("undo","redo"):
            RevisionService(self.window.db()).apply(*key,**options)
        else:
            if op=="correct":options["coordinates"]=self.window.tracks.draft().xyxy
            BoundingBoxService(self.window.db()).change(*key,**options)
        self.window.tracks.changed(r.track.track_id)
    def preview(self,pause=True):
        if pause:self.window.viewer.pause()
        self.clear();ctx=self.window.workspace.capture_context();record=self.window.tracks.selected()
        try:
            self.proposal=propose(self.window.db(),ctx.scope,record.track.track_id,ctx.frame_index,
                self.max_gap(ctx.scope),self.method.currentData())
        except ValueError as exc:
            self.info.setText(str(exc));return
        coords=self.proposal.coordinates
        # The editable draft is the proposal itself, never a second fixed-colour rectangle.
        surface=self.window.viewer.surface
        surface.set_draw_mode(True);surface.set_draft(coords[:2],coords[2:])
        self.update_point(surface.draft)
        self.info.setText(f"Unreviewed {self.proposal.method} proposal: frames {self.proposal.left}–{self.proposal.right}. Inspect evidence, edit if needed, then accept or reject.")
    def update_point(self,draft):
        if self.point_item is not None:
            self.window.viewer.surface.scene().removeItem(self.point_item);self.point_item=None
        self.position_tools()
        if self.proposal is None or draft is None:return
        x1,y1,x2,y2=draft.xyxy if hasattr(draft,"xyxy") else draft;x=(x1+x2)/2;y=(y1+y2)/2
        scene=self.window.viewer.surface.scene()
        pen=QPen(self.window.viewer.surface.draft_item.pen().color(),2);pen.setCosmetic(True)
        self.point_item=scene.addEllipse(x-3,y-3,6,6,pen);self.point_item.setZValue(110)
    def edit_proposal(self):
        if self.proposal is None:raise ValueError("Preview first")
        self.window.viewer.surface.set_draw_mode(True)
    def reject(self):
        self.clear();self.window.viewer.surface.clear_draft()
        self.info.setText("Proposal discarded; no research data saved.")
    def accept(self,next_frame=False):
        if self.proposal is None:raise ValueError("Preview first")
        self.window.viewer.pause();draft=self.window.tracks.draft()
        proposal=self.proposal;ctx=draft.context;record=self.window.tracks.selected()
        if (ctx.scope,ctx.frame_index,record.track.track_id)!=(proposal.scope,proposal.frame,proposal.track_id):
            raise ValueError("Selection changed; preview again")
        reason,ok=QInputDialog.getText(self,"Confirm observed geometry","Reason for accepting proposed box"+(" and centre" if self.pair.isChecked() else ""))
        if not ok:return
        self.window.workspace.require_current(ctx)
        accept(self.window.db(),proposal,coordinates=draft.xyxy,with_point=self.pair.isChecked(),
            confirmed=True,actor=self.window.scope_panel.actor(),reason=reason)
        self.window.tracks.changed(proposal.track_id)
        self.info.setText("Geometry accepted and recorded.")
        if next_frame and proposal.frame+1<ctx.scope.frame_count:self.window.viewer.seek(proposal.frame+1)
    def accept_point(self):
        from src.services.geometry_review_service import accept_point_only
        if self.proposal is None:raise ValueError("Preview the geometry first")
        self.window.viewer.pause();draft=self.window.tracks.draft()
        proposal=self.proposal
        if (draft.context.scope,draft.context.frame_index,self.window.tracks.selected().track.track_id)!=(proposal.scope,proposal.frame,proposal.track_id):
            raise ValueError("Selection changed")
        x1,y1,x2,y2=draft.xyxy
        text,ok=QInputDialog.getText(self,"Verify point only","Confirm actual observed point x,y in source pixels (box will not be stored)",text=f"{(x1+x2)/2},{(y1+y2)/2}")
        if not ok:return
        x,y=(float(v.strip()) for v in text.split(","))
        reason,ok=QInputDialog.getText(self,"Point review","Observed evidence/reason; do not approve an unobserved estimated point")
        if not ok:return
        self.window.workspace.require_current(draft.context)
        accept_point_only(self.window.db(),proposal,(x,y),actor=self.window.scope_panel.actor(),reason=reason,confirmed=True)
        self.window.tracks.changed(proposal.track_id)
        self.info.setText("Verified point stored as manual evidence; proposed box not stored.")
    def batch_review(self):
        from PySide6.QtWidgets import QDialog,QTableWidget,QTableWidgetItem,QDialogButtonBox,QMessageBox
        self.window.viewer.pause();ctx=self.window.workspace.capture_context();record=self.window.tracks.selected()
        text,ok=QInputDialog.getText(self,"Preview interpolation range","First,last frame (up to 500)",text=f"{ctx.frame_index},{min(ctx.scope.frame_count-1,ctx.frame_index+20)}")
        if not ok:return
        first,last=(int(x.strip()) for x in text.split(","))
        batch=preview_batch(self.window.db(),ctx.scope,record.track.track_id,first,last,self.max_gap(ctx.scope),self.method.currentData())
        dialog=QDialog(self);dialog.setWindowTitle("Unreviewed geometry proposals");dialog.resize(720,520)
        layout=QVBoxLayout(dialog);layout.addWidget(QLabel("Inspect each proposal; select only verified observations. Blocked frames cannot be saved."))
        table=QTableWidget(len(batch.proposals)+len(batch.blocked),4);table.setHorizontalHeaderLabels(["Accept","Frame","Bracket","Coordinates / blocked reason"])
        for i,p in enumerate(batch.proposals):
            check=QTableWidgetItem();check.setFlags(Qt.ItemIsEnabled|Qt.ItemIsUserCheckable);check.setCheckState(Qt.Unchecked);table.setItem(i,0,check)
            for j,value in enumerate((p.frame,f"{p.left}–{p.right}",str(tuple(round(x,2) for x in p.coordinates))),1):table.setItem(i,j,QTableWidgetItem(str(value)))
        for i,(frame,reason) in enumerate(batch.blocked,len(batch.proposals)):
            table.setItem(i,1,QTableWidgetItem(str(frame)));table.setItem(i,3,QTableWidgetItem(reason))
        layout.addWidget(table);table.resizeColumnsToContents()
        # View the actual video frame (without writing); dialog is modal so no competing edits.
        def inspect(row,_):
            if row<len(batch.proposals):
                self.window.viewer.seek(batch.proposals[row].frame)
                p=batch.proposals[row];self.window.viewer.surface.set_draw_mode(True)
                self.window.viewer.surface.set_draft(p.coordinates[:2],p.coordinates[2:])
        table.cellDoubleClicked.connect(lambda row,col:self.window.guarded(lambda:inspect(row,col)))
        layout.addWidget(QLabel("Double-click proposal row to display its actual video frame and proposed box in the workspace."))
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);layout.addWidget(buttons);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject)
        accepted=dialog.exec();self.window.viewer.surface.clear_draft()
        if not accepted:return
        frames=[p.frame for i,p in enumerate(batch.proposals) if table.item(i,0).checkState()==Qt.Checked]
        if not frames:return
        reason,ok=QInputDialog.getText(self,"Confirm paired batch" if self.pair.isChecked() else "Confirm batch",f"Save {len(frames)} verified frames atomically. Research evidence/reason")
        if not ok:return
        if self.window.workspace.state.scope!=batch.scope or self.window.tracks.selected().track.track_id!=batch.track_id:raise ValueError("Scope changed")
        accept_batch(self.window.db(),batch,frames,with_point=self.pair.isChecked(),confirmed=True,actor=self.window.scope_panel.actor(),reason=reason)
        self.window.tracks.changed(batch.track_id);self.info.setText(f"Accepted {len(frames)} proposals atomically.")
    def compare_history(self):
        from PySide6.QtWidgets import QDialog,QGraphicsScene,QGraphicsView,QDialogButtonBox
        self.window.viewer.pause();ctx,r,b=self.target()
        rows=BoundingBoxService(self.window.db()).history(ctx.scope.project_id,ctx.scope.video_id,r.track.track_id,b.box_id)
        if len(rows)<2:raise ValueError("At least two box revisions required")
        names=[f"r{x['revision']} · {x['operation']} · {x['reviewer_id']}" for x in rows]
        choices=[]
        for title in ("Before","After"):
            label,ok=QInputDialog.getItem(self,"Compare box revisions",title,names,editable=False)
            if not ok:return
            choices.append(rows[names.index(label)])
        self.window.workspace.require_current(ctx)
        pix=self.window.viewer.surface.original
        if pix is None:raise ValueError("Current frame unavailable")
        d=QDialog(self);d.setWindowTitle(f"Box #{b.box_id} · Source frame {b.frame_number}");d.resize(780,600)
        layout=QVBoxLayout(d);scene=QGraphicsScene(d);scene.addPixmap(pix);view=QGraphicsView(scene);layout.addWidget(view,1)
        for row,color,title in zip(choices,(QColor("#f5b041"),QColor("#38b9bc")),("Before (amber)","After (teal)")):
            coords=row["coordinates"]
            if row["is_active"] and all(v is not None for v in coords):
                x1,y1,x2,y2=coords;pen=QPen(color,3);pen.setCosmetic(True);scene.addRect(QRectF(x1,y1,x2-x1,y2-y1),pen)
            info=QLabel(f"{title} · r{row['revision']} · {row['operation']} · {row['reviewer_id']} · {row['created_at']} · {row['reason']}");info.setWordWrap(True);layout.addWidget(info)
        view.fitInView(scene.sceneRect(),Qt.KeepAspectRatio)
        buttons=QDialogButtonBox(QDialogButtonBox.Close);buttons.rejected.connect(d.reject);layout.addWidget(buttons);d.exec()
    def history(self):
        ctx,r,b=self.target()
        rows=BoundingBoxService(self.window.db()).history(ctx.scope.project_id,ctx.scope.video_id,r.track.track_id,b.box_id)
        self.info.setText("\n".join(f"{h['revision']} {h['operation']} · {h['reviewer_id']} · {h['created_at']} · {h['reason']}" for h in rows))

def install(window):
    window.keyframes=KeyframePanel(window)
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(window.keyframes)
    window.add_panel("Keyframes","Keyframes and revision",scroll,Qt.RightDockWidgetArea)
    surface=window.viewer.surface
    surface.setContextMenuPolicy(Qt.CustomContextMenu)
    def menu(pos):
        m=QMenu(surface)
        commands=[("Preview interpolation",window.keyframes.preview),("Load observed box",window.keyframes.load),("Save corrected observed box",lambda:window.keyframes.change("correct"))]
        if window.keyframes.proposal is not None:
            commands.extend((("Accept proposal",window.keyframes.accept),("Edit proposal",window.keyframes.edit_proposal),
                             ("Reject proposal",window.keyframes.reject),("Accept and next",lambda:window.keyframes.accept(True))))
        for label,fn in commands:
            action=m.addAction(label);action.triggered.connect(lambda checked=False,f=fn:window.guarded(f))
        m.exec(surface.mapToGlobal(pos))
    surface.customContextMenuRequested.connect(menu)
    for label,fn in (("Preview geometry",window.keyframes.preview),("Accept geometry",window.keyframes.accept),
                     ("Reject geometry",window.keyframes.reject),("Accept geometry and next",lambda:window.keyframes.accept(True)),
                     ("Load observed box",window.keyframes.load),("Correct observed box",lambda:window.keyframes.change("correct")),
                     ("Delete interior box",lambda:window.keyframes.change("delete")),("Restore interior box",lambda:window.keyframes.change("restore")),
                     ("Undo box revision",lambda:window.keyframes.change("undo")),("Redo box revision",lambda:window.keyframes.change("redo")),
                     ("Edit proposed geometry",window.keyframes.edit_proposal),("Batch geometry preview and review",window.keyframes.batch_review),
                     ("Box revision history",window.keyframes.history)):
        window.add_action(window.research_menu,label,fn)
