"""Verify Samsung One Hand Operation+ shortcut manifest, XML resources, and trampoline contract."""
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
ANDROID_NS = '{http://schemas.android.com/apk/res/android}'


class ShortcutResourcesTest(unittest.TestCase):
    def test_manifest_declares_shortcut_picker_trampoline_and_metadata(self):
        manifest = ET.parse(ROOT / 'apps/android/AndroidManifest.xml').getroot()
        app = manifest.find('application')
        self.assertIsNotNone(app)
        activities = {el.attrib.get(ANDROID_NS + 'name'): el for el in app.findall('activity')}

        trampoline = activities.get('local.airpods.handoffprobe.ShortcutTrampolineActivity')
        self.assertIsNotNone(trampoline)
        self.assertEqual(trampoline.attrib.get(ANDROID_NS + 'exported'), 'true')
        self.assertEqual(trampoline.attrib.get(ANDROID_NS + 'excludeFromRecents'), 'true')
        self.assertEqual(trampoline.attrib.get(ANDROID_NS + 'noHistory'), 'true')
        self.assertEqual(trampoline.attrib.get(ANDROID_NS + 'taskAffinity'), '')
        self.assertIn('Translucent', trampoline.attrib.get(ANDROID_NS + 'theme', ''))

        picker = activities.get('local.airpods.handoffprobe.ShortcutPickerActivity')
        self.assertIsNotNone(picker)
        self.assertEqual(picker.attrib.get(ANDROID_NS + 'exported'), 'true')
        picker_actions = [
            act.attrib.get(ANDROID_NS + 'name')
            for flt in picker.findall('intent-filter')
            for act in flt.findall('action')
        ]
        self.assertIn('android.intent.action.CREATE_SHORTCUT', picker_actions)

        main = activities.get('local.airpods.handoffprobe.MainActivity')
        self.assertIsNotNone(main)
        meta = {
            m.attrib.get(ANDROID_NS + 'name'): m.attrib.get(ANDROID_NS + 'resource')
            for m in main.findall('meta-data')
        }
        self.assertEqual(meta.get('android.app.shortcuts'), '@xml/shortcuts')

    def test_static_shortcuts_reference_existing_resources_and_trampoline(self):
        shortcuts_xml = ET.parse(ROOT / 'apps/android/res/xml/shortcuts.xml').getroot()
        strings_xml = ET.parse(ROOT / 'apps/android/res/values/strings.xml').getroot()
        string_names = {el.attrib['name'] for el in strings_xml.findall('string')}
        drawables = {p.stem for p in (ROOT / 'apps/android/res/drawable').glob('*.png')}

        shortcuts = shortcuts_xml.findall('shortcut')
        self.assertGreaterEqual(len(shortcuts), 3)
        self.assertLessEqual(len(shortcuts), 5)

        policy_source = (ROOT / 'apps/android/src/local/airpods/handoffprobe/ShortcutActionPolicy.java').read_text(encoding='utf-8')

        for sc in shortcuts:
            icon = sc.attrib.get(ANDROID_NS + 'icon', '')
            self.assertTrue(icon.startswith('@drawable/'), icon)
            self.assertIn(icon.removeprefix('@drawable/'), drawables)

            for attr in ('shortcutShortLabel', 'shortcutLongLabel'):
                ref = sc.attrib.get(ANDROID_NS + attr, '')
                self.assertTrue(ref.startswith('@string/'), ref)
                self.assertIn(ref.removeprefix('@string/'), string_names)

            intent = sc.find('intent')
            self.assertIsNotNone(intent)
            self.assertEqual(intent.attrib.get(ANDROID_NS + 'action'), 'local.airpods.handoffprobe.action.RUN_SHORTCUT')
            self.assertEqual(intent.attrib.get(ANDROID_NS + 'targetPackage'), 'lp.pods')
            self.assertEqual(intent.attrib.get(ANDROID_NS + 'targetClass'), 'local.airpods.handoffprobe.ShortcutTrampolineActivity')

            extras = {
                e.attrib.get(ANDROID_NS + 'name'): e.attrib.get(ANDROID_NS + 'value')
                for e in intent.findall('extra')
            }
            action_id = extras.get('shortcut_action', '')
            self.assertTrue(action_id)
            self.assertIn(f'"{action_id}"', policy_source)

    def test_appwidget_receiver_provider_metadata_and_layout_ids(self):
        manifest = ET.parse(ROOT / 'apps/android/AndroidManifest.xml').getroot()
        app = manifest.find('application')
        self.assertIsNotNone(app)
        receivers = {el.attrib.get(ANDROID_NS + 'name'): el for el in app.findall('receiver')}

        widget = receivers.get('local.airpods.handoffprobe.LinkPodsWidgetProvider')
        self.assertIsNotNone(widget)
        self.assertEqual(widget.attrib.get(ANDROID_NS + 'exported'), 'true')
        actions = [
            act.attrib.get(ANDROID_NS + 'name')
            for flt in widget.findall('intent-filter')
            for act in flt.findall('action')
        ]
        self.assertIn('android.appwidget.action.APPWIDGET_UPDATE', actions)
        meta = {
            m.attrib.get(ANDROID_NS + 'name'): m.attrib.get(ANDROID_NS + 'resource')
            for m in widget.findall('meta-data')
        }
        self.assertEqual(meta.get('android.appwidget.provider'), '@xml/linkpods_widget_info')

        info = ET.parse(ROOT / 'apps/android/res/xml/linkpods_widget_info.xml').getroot()
        self.assertEqual(info.attrib.get(ANDROID_NS + 'initialLayout'), '@layout/widget_linkpods')

        layout_text = (ROOT / 'apps/android/res/layout/widget_linkpods.xml').read_text(encoding='utf-8')
        for view_id in (
            'widget_header',
            'widget_title',
            'widget_badge',
            'widget_detail',
            'widget_btn_transparency',
            'widget_btn_anc',
            'widget_btn_cycle',
            'widget_btn_handoff',
            'widget_btn_yield',
            'widget_btn_keep_local',
        ):
            self.assertIn(f'@+id/{view_id}', layout_text)


if __name__ == '__main__':
    unittest.main()
