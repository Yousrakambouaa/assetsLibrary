"""Application workers stop cleanly during FastAPI lifespan shutdown."""

import asyncio
import unittest
from unittest.mock import Mock, patch

from app.main import create_app, lifespan


class LifespanTests(unittest.TestCase):
    def test_background_workers_are_stopped_and_joined(self):
        package_stop, package_thread = Mock(), Mock()
        unity_stop, unity_thread = Mock(), Mock()
        with (
            patch("app.services.package_previews.start_preparation",
                  return_value=(package_stop, package_thread)),
            patch("app.services.unity_worker.__main__.start_managed",
                  return_value=(unity_stop, unity_thread)),
            patch("app.main.engine.dispose") as dispose,
        ):
            async def exercise_lifespan():
                async with lifespan(create_app()):
                    pass

            asyncio.run(exercise_lifespan())

        package_stop.set.assert_called_once_with()
        package_thread.join.assert_called_once_with(timeout=5)
        unity_stop.set.assert_called_once_with()
        unity_thread.join.assert_called_once_with(timeout=5)
        dispose.assert_called_once_with()
