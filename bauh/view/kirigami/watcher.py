"""
The bridge between bauh's worker threads (bauh.view.qt.thread: AsyncAction, a ProcessWatcher) and the QML pages:
the questions of the gems (confirmations with forms), their messages, the output of the commands and the progress.

The forms of the gems are ViewComponents (bauh.api.abstract.view): FormSerializer turns them into plain data for QML
and writes the values chosen back into them (observers included, e.g. a file chosen fills the name field).
"""
import html
import re
import traceback
from typing import Optional, List, Dict, Any

from PyQt6.QtCore import QObject, pyqtSignal

from bauh.api.abstract.view import ViewComponent, TextComponent, SingleSelectComponent, MultipleSelectComponent, \
    TextInputComponent, FileChooserComponent, TwoStateButtonComponent, RangeInputComponent, FormComponent, \
    PanelComponent, TabGroupComponent, SpacerComponent, SelectViewType, MessageType

RE_TAG = re.compile(r'<[^>]+>')


def plain(text: Optional[str]) -> str:
    """ a label without the html the gems put in it """
    return html.unescape(RE_TAG.sub('', text or '')).strip()


class FormSerializer:
    """ ViewComponents <-> plain data. Each input gets an 'uid' the values come back with """

    def __init__(self):
        self.inputs: Dict[str, ViewComponent] = {}

    def serialize(self, components: Optional[List[ViewComponent]]) -> List[dict]:
        self.inputs = {}
        return [c for c in (self._item(comp) for comp in components or ()) if c]

    def refresh(self, components: Optional[List[ViewComponent]]) -> List[dict]:
        """ the same components again (their values may have changed through observers), same uids """
        self._next = 0
        return [c for c in (self._item(comp, keep=True) for comp in components or ()) if c]

    def _uid(self, comp: ViewComponent, keep: bool = False) -> str:
        if keep:
            for uid, known in self.inputs.items():
                if known is comp:
                    return uid

        uid = f'c{len(self.inputs)}'
        self.inputs[uid] = comp
        return uid

    def _item(self, comp: ViewComponent, keep: bool = False) -> Optional[dict]:
        if comp is None or isinstance(comp, SpacerComponent):
            return None

        if isinstance(comp, (FormComponent, PanelComponent)):
            return {'type': 'group', 'label': plain(getattr(comp, 'label', None)),
                    'children': [c for c in (self._item(child, keep) for child in comp.components or ()) if c]}

        if isinstance(comp, TabGroupComponent):
            return {'type': 'group', 'label': '',
                    'children': [{'type': 'group', 'label': plain(tab.label),
                                  'children': [c for c in [self._item(tab.get_content(), keep)] if c]}
                                 for tab in comp.tabs]}

        if isinstance(comp, TextComponent):
            return {'type': 'text', 'html': comp.value or ''}

        if isinstance(comp, SingleSelectComponent):
            options = comp.options or []
            current = next((idx for idx, o in enumerate(options) if o == comp.value), -1)
            return {'type': 'single', 'uid': self._uid(comp, keep), 'label': plain(comp.label),
                    'combo': comp.type == SelectViewType.COMBO, 'current': current,
                    'options': [{'label': plain(o.label), 'tooltip': plain(o.tooltip)} for o in options]}

        if isinstance(comp, MultipleSelectComponent):
            options = comp.options or []
            return {'type': 'multi', 'uid': self._uid(comp, keep), 'label': plain(comp.label),
                    'options': [{'label': plain(o.label), 'tooltip': plain(o.tooltip), 'checked': o in comp.values,
                                 'readOnly': bool(o.read_only)} for o in options]}

        if isinstance(comp, TextInputComponent):
            return {'type': 'input', 'uid': self._uid(comp, keep), 'label': plain(comp.label),
                    'value': comp.get_value() or '', 'placeholder': plain(comp.placeholder),
                    'readOnly': bool(comp.read_only), 'onlyInt': bool(comp.only_int), 'tooltip': plain(comp.tooltip)}

        if isinstance(comp, FileChooserComponent):
            return {'type': 'file', 'uid': self._uid(comp, keep), 'label': plain(comp.get_label()),
                    'path': comp.file_path or '', 'directory': bool(comp.directory),
                    'searchPath': comp.search_path or '',
                    'extensions': sorted(e for e in (comp.allowed_extensions or ()) if e and e != '*')}

        if isinstance(comp, TwoStateButtonComponent):
            return {'type': 'toggle', 'uid': self._uid(comp, keep), 'label': plain(comp.label), 'checked': bool(comp.state),
                    'tooltip': plain(comp.tooltip)}

        if isinstance(comp, RangeInputComponent):
            return {'type': 'range', 'uid': self._uid(comp, keep), 'label': plain(comp.label), 'min': comp.min,
                    'max': comp.max, 'step': comp.step or 1, 'value': comp.value}

        return {'type': 'text', 'html': f'<i>({comp.__class__.__name__})</i>'}

    def apply(self, uid: str, value: Any):
        """ a value chosen in QML, into its component (observers notified) """
        comp = self.inputs.get(uid)

        if comp is None:
            return

        try:
            if isinstance(comp, SingleSelectComponent):
                idx = int(value)
                comp.value = comp.options[idx] if 0 <= idx < len(comp.options) else None
            elif isinstance(comp, MultipleSelectComponent):
                chosen = {int(i) for i in (value or ())}
                comp.values = {o for idx, o in enumerate(comp.options) if idx in chosen}
            elif isinstance(comp, TextInputComponent):
                comp.set_value(str(value) if value is not None else '', caller=self)
            elif isinstance(comp, FileChooserComponent):
                comp.set_file_path(str(value) if value else None)
            elif isinstance(comp, TwoStateButtonComponent):
                comp.state = bool(value)
            elif isinstance(comp, RangeInputComponent):
                comp.value = int(value)
        except Exception:
            traceback.print_exc()


class ActionWatcher(QObject):
    """ follows the worker thread running an action, for the QML pages (one action at a time) """
    confirmRequested = pyqtSignal('QVariantMap')
    formUpdated = pyqtSignal('QVariantList')
    messageRequested = pyqtSignal(str, str, str)  # title, body, type: info | warning | error
    output = pyqtSignal(str)
    status = pyqtSignal(str)
    progress = pyqtSignal(float)
    passwordRequested = pyqtSignal()

    def __init__(self):
        super(ActionWatcher, self).__init__()
        self.serializer = FormSerializer()
        self.action = None
        self._components = None

    def bind(self, action):
        action.signal_confirmation.connect(self._on_confirmation)
        action.signal_output.connect(self.output)
        action.signal_message.connect(self._on_message)
        action.signal_status.connect(self.status)
        action.signal_substatus.connect(self._on_substatus)
        action.signal_progress.connect(lambda p: self.progress.emit(float(p)))
        action.signal_root_password.connect(self._on_root_password)
        return action

    def _on_substatus(self, text: str):
        if text:
            self.status.emit(plain(text))

    def _on_confirmation(self, msg: dict):
        self._components = msg.get('components')
        self.confirmRequested.emit({'title': plain(msg.get('title')), 'body': msg.get('body') or '',
                                    'confirm': plain(msg.get('confirmation_label')) or 'Procedi',
                                    'deny': plain(msg.get('deny_label')) or 'Annulla',
                                    'denyButton': msg.get('deny_button', True) is not False,
                                    'confirmButton': msg.get('confirmation_button', True) is not False,
                                    'components': self.serializer.serialize(self._components)})

    def change(self, values: dict):
        """ a watched value changed while the form is open: the observers may change other fields """
        for uid, value in (values or {}).items():
            self.serializer.apply(uid, value)

        self.formUpdated.emit(self.serializer.refresh(self._components))

    def answer(self, confirmed: bool, values: dict):
        for uid, value in (values or {}).items():
            self.serializer.apply(uid, value)

        if self.action:
            self.action.confirm(bool(confirmed))

    def _on_message(self, msg: dict):
        type_ = msg.get('type')
        kind = 'error' if type_ == MessageType.ERROR else 'warning' if type_ == MessageType.WARNING else 'info'
        self.messageRequested.emit(plain(msg.get('title')), msg.get('body') or '', kind)

    def _on_root_password(self):
        self.passwordRequested.emit()

    def set_password(self, valid: bool, password: Optional[str]):
        if self.action:
            self.action.set_root_password(valid, password)
