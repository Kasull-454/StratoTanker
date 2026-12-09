import os
from unittest import TestCase

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from bauh.api.abstract.view import FileChooserComponent, TextInputComponent, SingleSelectComponent, InputOption, \
    SelectViewType, FormComponent, MultipleSelectComponent, TwoStateButtonComponent, TextComponent
from bauh.gems.appimage.controller import ManualInstallationFileObserver
from bauh.view.kirigami.watcher import FormSerializer, plain


class FormSerializerTest(TestCase):

    def test_plain(self):
        self.assertEqual('Install Demo?', plain('<p>Install <b>Demo</b>?</p>'))

    def test_file_chosen__observers_fill_the_form(self):
        """ the AppImage form: the name and the version come from the file name """
        name, version = TextInputComponent(label='Name'), TextInputComponent(label='Version')
        chooser = FileChooserComponent(label='file', allowed_extensions={'AppImage', '*'})
        chooser.observers.append(ManualInstallationFileObserver(name, version))
        form = FormComponent(label='', components=[chooser, name, version])

        serializer = FormSerializer()
        data = serializer.serialize([form])
        group = data[0]
        self.assertEqual('group', group['type'])
        self.assertEqual(['file', 'input', 'input'], [c['type'] for c in group['children']])
        self.assertEqual(['AppImage'], group['children'][0]['extensions'])

        serializer.apply(group['children'][0]['uid'], '/tmp/x/Demo-1.2.3-x86_64.AppImage')
        refreshed = serializer.refresh([form])[0]['children']
        self.assertEqual(group['children'][1]['uid'], refreshed[1]['uid'])  # same uids after a refresh
        self.assertEqual('Demo', refreshed[1]['value'])
        self.assertEqual('1.2.3', refreshed[2]['value'])

    def test_apply_values(self):
        options = [InputOption(label='user', value='user'), InputOption(label='system', value='system')]
        single = SingleSelectComponent(type_=SelectViewType.RADIO, label='', options=options, default_option=options[0])
        multi = MultipleSelectComponent(label='', options=options, default_options={options[0]})
        toggle = TwoStateButtonComponent(label='x')
        serializer = FormSerializer()
        data = serializer.serialize([TextComponent('<b>hi</b>'), single, multi, toggle])

        self.assertEqual(['text', 'single', 'multi', 'toggle'], [c['type'] for c in data])
        self.assertEqual(0, data[1]['current'])
        self.assertEqual([True, False], [o['checked'] for o in data[2]['options']])

        serializer.apply(data[1]['uid'], 1)
        serializer.apply(data[2]['uid'], [1])
        serializer.apply(data[3]['uid'], True)
        self.assertEqual('system', single.get_selected())
        self.assertEqual(['system'], multi.get_selected_values())
        self.assertTrue(toggle.state)
