# 시안용 첫 주문: 재질 + 가구 그림 두 그림체
FLAT = ' Perfectly flat straight-on top-down macro scan, evenly lit, no shadows, no vignette, no objects, no text, fills the whole frame edge to edge, uniform scale. Seamless material texture photo.'
R = ' Photorealistic product photo, modern Scandinavian Korean home style. Exactly one single object, complete, centered with space around it, seen from the front-left at about 35 degrees and slightly above, on a plain white background, soft even studio light, no shadow on the ground, no text.'
S = ' Cute soft stylized 3D render like a cozy toy dollhouse game, chubby rounded simple shapes, smooth matte clay and soft fabric, warm pastel colors. Exactly one single object, complete, centered with space around it, seen from the front-left at about 35 degrees and slightly above, on a plain white background, soft even light, no shadow on the ground, no text.'
T = {
 'sofa': 'A three-seat fabric sofa in light warm grey-beige linen with plump seat cushions, back cushions, slim armrests and short wooden legs.',
 'chair': 'A dining chair with a curved light oak wooden backrest, a padded light grey fabric seat and four slim tapered oak legs.',
 'plant': 'A tall indoor fiddle leaf fig plant with many big glossy green leaves in a round matte white ceramic pot.',
 'lamp': 'A floor lamp with a round weighted base, a slim straight vertical black metal pole and a wide white fabric drum lampshade.',
 'bed': 'A double bed with an upholstered light grey fabric headboard, a wooden frame, a thick white mattress, a fluffy folded beige duvet and two white pillows.',
 'tree': 'A lush round leafy green deciduous garden tree with a brown trunk, full dense canopy.',
}
ORDERS = {
 'tex_wood': ('A light natural oak wood veneer surface, long straight parallel vertical grain running from top to bottom, fine pores, no knots, no plank gaps.' + FLAT, 1024, 1024),
 'tex_fabric': ('A tightly woven light grey linen upholstery fabric, visible fine thread weave.' + FLAT, 1024, 1024),
 'tex_marble': ('A polished white engineered quartz stone countertop with very soft faint grey veins.' + FLAT, 1024, 1024),
 'tex_wall': ('A matte off-white painted wallpaper with a very subtle fine linen plaster relief.' + FLAT, 1024, 1024),
 'tex_grass': ('A dense healthy short green lawn grass seen from directly above.' + FLAT, 1024, 1024),
 'tex_tile': ('A single large light warm grey porcelain stone tile surface with very subtle natural cloudy variation.' + FLAT, 1024, 1024),
 'tex_books': ('A long straight row of about thirty books standing upright tightly side by side, only the spines visible, seen exactly from the front, muted harmonious colors of cream, navy, forest green, terracotta, grey and mustard, different heights and thicknesses, blank spines with simple decorative lines, on a plain pure white background, flat even light, orthographic, no shelf.', 1536, 512),
 'tex_rug': ('A rectangular hand woven wool area rug seen exactly from directly above filling the entire frame edge to edge, cream background with a subtle beige geometric diamond line pattern and a thin border, soft pile, flat even light.', 1408, 1024),
 'tex_clothes': ('Six shirts and coats hanging on a clothes rail, seen exactly from the front, each separate with gaps, muted beige, navy, white, olive, grey colors, plain pure white background, flat even light.', 1536, 768),
 'pano': ('A wide 360 degree equirectangular panorama of a quiet Korean residential hillside neighborhood in spring, low green hills on the horizon in the middle, fresh trees, blue sky with soft clouds, warm morning light, no people, no text.', 2048, 1024),
 'tv': ('A calm cinematic landscape photo of a mountain lake at sunrise with mist and pine trees.', 1280, 720),
 **{'r_' + k: (v + R, 1024, 1024) for k, v in T.items()}, **{'s_' + k: (v + S, 1024, 1024) for k, v in T.items()},
}
