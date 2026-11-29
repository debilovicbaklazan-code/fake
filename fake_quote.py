# meta developer: @palko
# scope: hikka_only
# scope: hikka_min 1.3.0
# requires: pillow

import io
import os
import textwrap
from PIL import Image, ImageDraw, ImageFont
from telethon.tl.types import User
from .. import loader, utils


@loader.tds
class FakeQuoteMod(loader.Module):
    """Генератор фейковых скриншотов-цитат сообщений от любого пользователя"""

    strings = {
        "name": "FakeQuote",
        "cfg_bg": "Цвет фона (HEX, например: #141418)",
        "cfg_bubble": "Цвет пузыря сообщения (HEX, например: #22232b)",
        "cfg_text": "Цвет основного текста (HEX, например: #f2f3f5)",
        "no_args": "<b>[FakeQuote]</b> Формат: <code>.fq @username | текст</code> или реплаем <code>.fq текст</code>.",
        "user_err": "<b>[FakeQuote]</b> Не удалось найти пользователя.",
        "rendering": "<b>[FakeQuote]</b> Рисую карточку...",
    }

    def __init__(self):
        self.config = loader.ModuleConfig(
            loader.ConfigValue(
                "bg_color",
                "#141418",
                lambda: self.strings["cfg_bg"],
                validator=loader.validators.String(),
            ),
            loader.ConfigValue(
                "bubble_color",
                "#22232b",
                lambda: self.strings["cfg_bubble"],
                validator=loader.validators.String(),
            ),
            loader.ConfigValue(
                "text_color",
                "#f2f3f5",
                lambda: self.strings["cfg_text"],
                validator=loader.validators.String(),
            ),
        )

    async def client_ready(self, client, db):
        self.client = client
        self.db = db

    def _load_font(self, size: int, bold: bool = False):
        candidates = (
            [
                "/system/fonts/Roboto-Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
            ]
            if bold
            else [
                "/system/fonts/Roboto-Regular.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/TTF/DejaVuSans.ttf",
            ]
        )
        for path in candidates:
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, size=size)
                except Exception:
                    pass
        return ImageFont.load_default()

    def _parse_hex(self, value: str, fallback: tuple) -> tuple:
        val = (value or "").strip().lstrip("#")
        if len(val) == 6:
            try:
                return tuple(int(val[i : i + 2], 16) for i in (0, 2, 4))
            except ValueError:
                pass
        return fallback

    def _render_quote(
        self,
        display_name: str,
        quote_text: str,
        time_str: str,
        avatar_bytes: bytes | None,
    ) -> io.BytesIO:
        bg_rgb = self._parse_hex(self.config["bg_color"], (20, 20, 24))
        bubble_rgb = self._parse_hex(self.config["bubble_color"], (34, 35, 43))
        text_rgb = self._parse_hex(self.config["text_color"], (242, 243, 245))
        accent_rgb = (224, 79, 95)
        muted_rgb = (145, 148, 161)

        font_name = self._load_font(26, bold=True)
        font_body = self._load_font(25, bold=False)
        font_time = self._load_font(19, bold=False)
        font_init = self._load_font(30, bold=True)

        wrapped_lines = []
        for raw_line in quote_text.splitlines() or [""]:
            parts = textwrap.wrap(raw_line, width=38) or [""]
            wrapped_lines.extend(parts)

        line_h = 34
        padding_outer = 28
        avatar_size = 68
        gap = 18
        bubble_pad_x = 24
        bubble_pad_y = 18

        body_height = max(1, len(wrapped_lines)) * line_h
        bubble_w = 560
        bubble_h = bubble_pad_y * 2 + 36 + body_height + 24
        canvas_w = padding_outer * 2 + avatar_size + gap + bubble_w
        canvas_h = max(avatar_size + padding_outer * 2, bubble_h + padding_outer * 2)

        img = Image.new("RGBA", (canvas_w, canvas_h), bg_rgb + (255,))
        draw = ImageDraw.Draw(img)

        # Аватар
        av_x = padding_outer
        av_y = canvas_h - padding_outer - avatar_size
        mask = Image.new("L", (avatar_size, avatar_size), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, avatar_size, avatar_size), fill=255)

        if avatar_bytes:
            try:
                av_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
                av_img = av_img.resize((avatar_size, avatar_size), Image.Resampling.LANCZOS)
                img.paste(av_img, (av_x, av_y), mask)
            except Exception:
                avatar_bytes = None

        if not avatar_bytes:
            av_placeholder = Image.new("RGBA", (avatar_size, avatar_size), accent_rgb + (255,))
            p_draw = ImageDraw.Draw(av_placeholder)
            initial = (display_name.strip()[:1] or "?").upper()
            bbox = p_draw.textbbox((0, 0), initial, font=font_init)
            iw, ih = bbox[2] - bbox[0], bbox[3] - bbox[1]
            p_draw.text(
                ((avatar_size - iw) / 2, (avatar_size - ih) / 2 - 3),
                initial,
                font=font_init,
                fill=(255, 255, 255, 255),
            )
            img.paste(av_placeholder, (av_x, av_y), mask)

        # Пузырь сообщения
        bx1 = av_x + avatar_size + gap
        by1 = padding_outer
        bx2 = bx1 + bubble_w
        by2 = by1 + bubble_h
        draw.rounded_rectangle(
            (bx1, by1, bx2, by2),
            radius=22,
            fill=bubble_rgb + (255,),
        )

        # Имя отправителя
        tx = bx1 + bubble_pad_x
        ty = by1 + bubble_pad_y
        draw.text((tx, ty), display_name[:32], font=font_name, fill=accent_rgb + (255,))
        ty += 38

        # Текст сообщения
        for line in wrapped_lines:
            draw.text((tx, ty), line, font=font_body, fill=text_rgb + (255,))
            ty += line_h

        # Время в правом нижнем углу пузыря
        tbbox = draw.textbbox((0, 0), time_str, font=font_time)
        tw = tbbox[2] - tbbox[0]
        draw.text(
            (bx2 - bubble_pad_x - tw, by2 - bubble_pad_y - 20),
            time_str,
            font=font_time,
            fill=muted_rgb + (255,),
        )

        out = io.BytesIO()
        out.name = "quote.webp"
        img.save(out, format="WEBP")
        out.seek(0)
        return out

    @loader.command()
    async def fq(self, message):
        """Создать карточку-цитату: реплай .fq текст ИЛИ .fq @user | текст"""
        raw = utils.get_args_raw(message)
        reply = await message.get_reply_message()

        target_entity = None
        quote_text = ""

        if reply and reply.sender:
            target_entity = reply.sender
            quote_text = raw.strip() or (reply.raw_text or "").strip()
        elif "|" in raw:
            user_part, text_part = raw.split("|", 1)
            quote_text = text_part.strip()
            user_arg = user_part.strip()
            if user_arg.lstrip("-").isdigit():
                user_arg = int(user_arg)
            try:
                target_entity = await self.client.get_entity(user_arg)
            except Exception:
                await utils.answer(message, self.strings["user_err"])
                return
        else:
            await utils.answer(message, self.strings["no_args"])
            return

        if not quote_text:
            await utils.answer(message, self.strings["no_args"])
            return

        status = await utils.answer(message, self.strings["rendering"])

        if isinstance(target_entity, User):
            display_name = " ".join(
                p for p in [target_entity.first_name, target_entity.last_name] if p
            ) or (f"@{target_entity.username}" if target_entity.username else "Пользователь")
        else:
            display_name = getattr(target_entity, "title", None) or "Пользователь"

        avatar_bytes = None
        try:
            avatar_bytes = await self.client.download_profile_photo(target_entity, file=bytes)
        except Exception:
            avatar_bytes = None

        time_str = message.date.strftime("%H:%M") if message.date else "12:00"
        sticker_buf = self._render_quote(display_name, quote_text, time_str, avatar_bytes)

        await self.client.send_file(
            message.chat_id,
            sticker_buf,
            reply_to=reply.id if reply else None,
        )
        await status.delete()
