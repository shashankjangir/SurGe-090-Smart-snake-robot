"""Controller node connection and cleanup with mocked HTTP and gamepad only."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('controller_audit', Path(__file__).resolve().parents[1] / 'controller_node.py')
node = importlib.util.module_from_spec(spec)
spec.loader.exec_module(node)


class ControllerConnectionTests(unittest.TestCase):
    def setUp(self):
        self.requests = Mock(RequestException=OSError)
        modules = patch.dict('sys.modules', {'requests': self.requests})
        modules.start()
        self.addCleanup(modules.stop)

    def test_cli_reports_link_failure_without_traceback(self):
        with patch.object(node.sys, 'argv', ['controller_node.py']), \
             patch.object(node, 'run_controller', side_effect=RuntimeError('Link unavailable')), \
             patch('builtins.print') as output:
            self.assertEqual(node.main(), 1)
        output.assert_called_once_with('Controller: Link unavailable', file=node.sys.stderr)

    def test_control_and_public_stop_without_login(self):
        for generation in ('2.1', '3'):
            with self.subTest(generation=generation):
                client = Mock()
                client.post.return_value.json.return_value = {'run_id': 'offline-run'}
                client.get.return_value.json.return_value = {'is_running': False, 'is_paused': True}
                pygame = Mock()
                pygame.joystick.get_count.return_value = 1
                joystick = Mock(spec=['init', 'get_instance_id', 'get_numaxes',
                                      'get_numbuttons', 'get_button', 'get_axis'])
                pygame.joystick.Joystick.return_value = joystick
                joystick.get_numaxes.return_value = 6
                joystick.get_numbuttons.return_value = 8
                joystick.get_instance_id.return_value = 42
                pygame.JOYDEVICEREMOVED = 1542
                pygame.event.get.side_effect = [
                    [Mock(type=1542, instance_id=99)], [], [], [], [Mock(type=1542, instance_id=42)]]
                joystick.get_button.side_effect = [0] * 8 + [1, 0, 0, 0, 1, 0, 0, 0] + [0, 0, 0, 0, 1, 0, 0, 0] + [0, 1, 0, 0, 1, 0, 0, 0]
                joystick.get_axis.side_effect = lambda i: -1. if i == 5 else 0.
                with patch('requests.Session', return_value=client), \
                     patch.dict('sys.modules', {'pygame': pygame}), patch.object(node.time, 'sleep'):
                    node.run_controller(generation=generation)
                paths = [call.args[0].split(':5000')[1] for call in client.post.call_args_list]
                self.assertIn('/api/controller' if generation == '2.1' else '/api/gen3/start', paths)
                self.assertIn('/api/stop' if generation == '2.1' else '/api/gen3/stop', paths)
                self.assertIn('/api/controller' if generation == '2.1' else '/api/gen3/controller', paths)
                self.assertTrue(all('/session' not in path for path in paths))
                client.close.assert_called_once()
