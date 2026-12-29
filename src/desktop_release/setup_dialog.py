"""First-run connection wizard. No server install, DB credential upload or silent writes."""
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QLineEdit,QSpinBox,
    QLabel,QPushButton,QHBoxLayout,QFileDialog,QCheckBox,QMessageBox,QDialogButtonBox,
    QComboBox,QApplication)
from sqlalchemy.engine import make_url
from .profile import ConnectionProfile, load_profile, save_profile, import_env, environment_profile
from .paths import app_home,config_path
from .database import check_database
from .version import VERSION,DB_HEAD


class SetupDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"UBAAS {VERSION} | Research database");self.resize(570,380)
        self.profile=None
        layout=QVBoxLayout(self)
        tip=QLabel("Connect to your existing PostgreSQL server or a new, empty database and choose your research storage folder. No existing data will be moved or deleted.")
        tip.setWordWrap(True);layout.addWidget(tip)
        form=QFormLayout();layout.addLayout(form)
        self.host=QLineEdit("127.0.0.1");self.port=QSpinBox();self.port.setRange(1,65535);self.port.setValue(5433)
        self.database=QLineEdit("ubaas_db");self.user=QLineEdit("ubaas_user");self.password=QLineEdit();self.password.setEchoMode(QLineEdit.Password)
        self.ssl=QComboBox();self.ssl.addItems(["", "verify-full"])
        self.storage=QLineEdit(str(app_home()/"data"))
        for label,widget in (("Host",self.host),("Port",self.port),("Database",self.database),("Role",self.user),("Password",self.password),("TLS (remote: verify-full)",self.ssl)):
            form.addRow(label,widget)
        row=QHBoxLayout();row.addWidget(self.storage);browse=QPushButton("Browse…");row.addWidget(browse)
        browse.clicked.connect(self.browse);form.addRow("Data directory",row)
        self.remember=QCheckBox("Remember connection and password in my local user profile (plaintext)")
        layout.addWidget(self.remember)
        self.status=QLabel("The PostgreSQL service and login must already exist.");self.status.setWordWrap(True);layout.addWidget(self.status)
        buttons=QDialogButtonBox(QDialogButtonBox.Cancel);layout.addWidget(buttons)
        imp=buttons.addButton("Import existing .env…",QDialogButtonBox.ActionRole);imp.clicked.connect(self.import_existing)
        check=buttons.addButton("Test connection",QDialogButtonBox.ActionRole);check.clicked.connect(self.test)
        start=buttons.addButton("Open workspace",QDialogButtonBox.AcceptRole);start.clicked.connect(self.open_workspace)
        buttons.rejected.connect(self.reject)
        self._sslrootcert=None
        try:
            profile=environment_profile() or load_profile(config_path())
            if profile:
                self.fill(profile);self.remember.setChecked(config_path().is_file())
        except Exception:
            self.status.setText("A saved or environment profile is invalid. Enter the connection manually.")

    def fill(self,profile):
        u=make_url(profile.url)
        self.host.setText(u.host);self.port.setValue(u.port or 5432)
        self.database.setText(u.database);self.user.setText(u.username);self.password.setText(u.password or "")
        self.ssl.setCurrentText(u.query.get("sslmode",""));self._sslrootcert=u.query.get("sslrootcert")
        self.storage.setText(str(profile.storage))

    def values(self):
        p=ConnectionProfile.from_fields(self.host.text().strip(),self.port.value(),self.database.text().strip(),
              self.user.text().strip(),self.password.text(),self.storage.text().strip(),self.ssl.currentText())
        if self._sslrootcert and self.ssl.currentText()=="verify-full":
            u=make_url(p.url).update_query_dict({"sslrootcert": self._sslrootcert})
            p=ConnectionProfile(u.render_as_string(hide_password=False),p.storage)
        return p

    def browse(self):
        path=QFileDialog.getExistingDirectory(self,"Research data directory",self.storage.text())
        if path:self.storage.setText(path)

    def import_existing(self):
        path,_=QFileDialog.getOpenFileName(self,"Select existing UBAAS .env", "", "All files (*)")
        if not path:return
        try:self.fill(import_env(path));self.status.setText("Imported fields only. Nothing has been saved or changed.")
        except Exception:self.status.setText("Could not read the selected configuration.")

    def inspect(self):
        p=self.values()
        state=check_database(p)
        return p,state

    def test(self):
        try:
            _,state=self.inspect()
            self.status.setText({"ready":f"Connected. Schema {DB_HEAD} is ready.",
                "empty":"Connected to an empty public schema. Open workspace to initialize it with confirmation.",
                "incompatible":"Connected, but schema is incompatible. Back up and use the matching source version or a new empty database."}[state])
        except Exception as exc:self.status.setText(f"Connection or configuration failed ({type(exc).__name__}). Check server, role, password, TLS and database name.")

    def open_workspace(self):
        try:
            p,state=self.inspect()
            if state=="incompatible":
                self.status.setText("Incompatible or nonempty unknown database. Nothing modified; select a compatible database.");return
            if state=="empty":
                if QMessageBox.question(self,"Initialize empty database",
                    f"Create the UBAAS schema in database {make_url(p.url).database}? This runs the bundled migrations. No other database will be created or deleted.")!=QMessageBox.Yes:return
                if check_database(p,initialize=True)!="ready":raise RuntimeError("Schema not ready")
            p.storage.mkdir(parents=True,exist_ok=True)
            if self.remember.isChecked():save_profile(config_path(),p)
            else:
                # Do not silently erase previously saved credentials.
                if config_path().is_file() and QMessageBox.question(self,"Forget saved connection",
                    "Delete the previously saved local login profile? This does not affect the database or research files.")==QMessageBox.Yes:
                    config_path().unlink()
            self.profile=p;self.accept()
        except Exception as exc:
            self.status.setText(f"Could not open workspace ({type(exc).__name__}). Check database, permissions and data directory. No research files have been deleted.")
