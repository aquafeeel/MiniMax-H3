from unittest import TestCase

from PIL import Image

from h3_prompt_optimizer.skill_loader import resource_path


class BundledResourceTests(TestCase):
    def test_author_wechat_qr_is_bundled_and_readable(self):
        with resource_path("author-wechat.jpg").open("rb") as stream:
            image = Image.open(stream)
            image.verify()
        self.assertGreater(image.width, 500)
        self.assertGreater(image.height, 500)
