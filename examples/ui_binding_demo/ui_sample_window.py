# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'sample_window.ui'
##
## Created by: Qt User Interface Compiler version 6.12.1
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QApplication, QGroupBox, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QPushButton, QSizePolicy,
    QTabWidget, QVBoxLayout, QWidget)

class Ui_SampleUiWindow(object):
    def setupUi(self, SampleUiWindow):
        if not SampleUiWindow.objectName():
            SampleUiWindow.setObjectName(u"SampleUiWindow")
        SampleUiWindow.resize(680, 440)
        self.rootLayout = QVBoxLayout(SampleUiWindow)
        self.rootLayout.setObjectName(u"rootLayout")
        self.lblHeader = QLabel(SampleUiWindow)
        self.lblHeader.setObjectName(u"lblHeader")

        self.rootLayout.addWidget(self.lblHeader)

        self.groupButtons = QGroupBox(SampleUiWindow)
        self.groupButtons.setObjectName(u"groupButtons")
        self.buttonsLayout = QHBoxLayout(self.groupButtons)
        self.buttonsLayout.setObjectName(u"buttonsLayout")
        self.btnHome = QPushButton(self.groupButtons)
        self.btnHome.setObjectName(u"btnHome")
        icon = QIcon()
        icon.addFile(u"icons/home.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.btnHome.setIcon(icon)
        self.btnHome.setIconSize(QSize(20, 20))

        self.buttonsLayout.addWidget(self.btnHome)

        self.btnSettings = QPushButton(self.groupButtons)
        self.btnSettings.setObjectName(u"btnSettings")
        icon1 = QIcon()
        icon1.addFile(u"icons/settings.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.btnSettings.setIcon(icon1)
        self.btnSettings.setIconSize(QSize(20, 20))

        self.buttonsLayout.addWidget(self.btnSettings)

        self.btnFavorite = QPushButton(self.groupButtons)
        self.btnFavorite.setObjectName(u"btnFavorite")
        icon2 = QIcon()
        icon2.addFile(u"icons/star.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.btnFavorite.setIcon(icon2)
        self.btnFavorite.setIconSize(QSize(20, 20))

        self.buttonsLayout.addWidget(self.btnFavorite)

        self.btnDelete = QPushButton(self.groupButtons)
        self.btnDelete.setObjectName(u"btnDelete")
        icon3 = QIcon()
        icon3.addFile(u"icons/trash.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.btnDelete.setIcon(icon3)
        self.btnDelete.setIconSize(QSize(20, 20))

        self.buttonsLayout.addWidget(self.btnDelete)


        self.rootLayout.addWidget(self.groupButtons)

        self.actionsRow = QHBoxLayout()
        self.actionsRow.setObjectName(u"actionsRow")
        self.btnSwitchDark = QPushButton(SampleUiWindow)
        self.btnSwitchDark.setObjectName(u"btnSwitchDark")

        self.actionsRow.addWidget(self.btnSwitchDark)

        self.btnSwitchLight = QPushButton(SampleUiWindow)
        self.btnSwitchLight.setObjectName(u"btnSwitchLight")

        self.actionsRow.addWidget(self.btnSwitchLight)

        self.btnRecolorDelete = QPushButton(SampleUiWindow)
        self.btnRecolorDelete.setObjectName(u"btnRecolorDelete")

        self.actionsRow.addWidget(self.btnRecolorDelete)

        self.btnResetDelete = QPushButton(SampleUiWindow)
        self.btnResetDelete.setObjectName(u"btnResetDelete")

        self.actionsRow.addWidget(self.btnResetDelete)


        self.rootLayout.addLayout(self.actionsRow)

        self.tabWidget = QTabWidget(SampleUiWindow)
        self.tabWidget.setObjectName(u"tabWidget")
        self.tabHome = QWidget()
        self.tabHome.setObjectName(u"tabHome")
        self.tabHomeLayout = QVBoxLayout(self.tabHome)
        self.tabHomeLayout.setObjectName(u"tabHomeLayout")
        self.listWidget = QListWidget(self.tabHome)
        __qlistwidgetitem = QListWidgetItem(self.listWidget)
        __qlistwidgetitem.setIcon(icon2)
        __qlistwidgetitem1 = QListWidgetItem(self.listWidget)
        __qlistwidgetitem1.setIcon(icon1)
        self.listWidget.setObjectName(u"listWidget")
        self.listWidget.setAlternatingRowColors(True)

        self.tabHomeLayout.addWidget(self.listWidget)

        self.tabWidget.addTab(self.tabHome, icon, "")
        self.tabSettings = QWidget()
        self.tabSettings.setObjectName(u"tabSettings")
        self.tabSettingsLayout = QVBoxLayout(self.tabSettings)
        self.tabSettingsLayout.setObjectName(u"tabSettingsLayout")
        self.lblTabInfo = QLabel(self.tabSettings)
        self.lblTabInfo.setObjectName(u"lblTabInfo")

        self.tabSettingsLayout.addWidget(self.lblTabInfo)

        self.tabWidget.addTab(self.tabSettings, icon1, "")

        self.rootLayout.addWidget(self.tabWidget)


        self.retranslateUi(SampleUiWindow)

        QMetaObject.connectSlotsByName(SampleUiWindow)
    # setupUi

    def retranslateUi(self, SampleUiWindow):
        SampleUiWindow.setWindowTitle(QCoreApplication.translate("SampleUiWindow", u"Qt Designer .ui Auto-Binding Sample", None))
        self.lblHeader.setText(QCoreApplication.translate("SampleUiWindow", u"Icons below are declared directly in sample_window.ui (Designer icon + dynamic svgIconColor).", None))
        self.groupButtons.setTitle(QCoreApplication.translate("SampleUiWindow", u"Auto-Bound Buttons (Theme vs Per-Icon Override)", None))
        self.btnHome.setText(QCoreApplication.translate("SampleUiWindow", u"Home (Theme)", None))
        self.btnSettings.setText(QCoreApplication.translate("SampleUiWindow", u"Theme Settings...", None))
        self.btnFavorite.setText(QCoreApplication.translate("SampleUiWindow", u"Favorite (color_overrides)", None))
        self.btnDelete.setText(QCoreApplication.translate("SampleUiWindow", u"Delete (svgIconColor)", None))
        self.btnDelete.setProperty(u"svgIconColor", QCoreApplication.translate("SampleUiWindow", u"#F87171", None))
        self.btnSwitchDark.setText(QCoreApplication.translate("SampleUiWindow", u"Preset: Tokyo Violet", None))
        self.btnSwitchLight.setText(QCoreApplication.translate("SampleUiWindow", u"Preset: Warm Paper (Light)", None))
        self.btnRecolorDelete.setText(QCoreApplication.translate("SampleUiWindow", u"Recolor Delete -> Purple", None))
        self.btnResetDelete.setText(QCoreApplication.translate("SampleUiWindow", u"Reset Delete to Theme", None))

        __sortingEnabled = self.listWidget.isSortingEnabled()
        self.listWidget.setSortingEnabled(False)
        ___qlistwidgetitem = self.listWidget.item(0)
        ___qlistwidgetitem.setText(QCoreApplication.translate("SampleUiWindow", u"List Item 1 (auto-bound SVG icon from .ui)", None))
        ___qlistwidgetitem1 = self.listWidget.item(1)
        ___qlistwidgetitem1.setText(QCoreApplication.translate("SampleUiWindow", u"List Item 2 (auto-bound SVG icon from .ui)", None))
        self.listWidget.setSortingEnabled(__sortingEnabled)

        self.tabWidget.setTabText(self.tabWidget.indexOf(self.tabHome), QCoreApplication.translate("SampleUiWindow", u"Home Tab", None))
        self.lblTabInfo.setText(QCoreApplication.translate("SampleUiWindow", u"Tab icons declared in Qt Designer are also bound automatically via bind_tab().", None))
        self.tabWidget.setTabText(self.tabWidget.indexOf(self.tabSettings), QCoreApplication.translate("SampleUiWindow", u"Settings Tab", None))
    # retranslateUi

