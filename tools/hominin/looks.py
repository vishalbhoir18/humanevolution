"""Inferred soft-tissue appearance for each stage.

`groom` describes the hair cards (hair.py): per region a strand texture
(`tile`), card length and width in cm, density in cards per cm^2 at full
cover, how far hair lifts off the skin (`lift`, degrees), how much it hangs
(`droop`) and hugs the surface (`hug`).

None of this fossilises.  Each entry records the reasoning so the site can
show visitors which parts of a reconstruction are evidence and which are
informed inference.  Colours are sRGB 0-255.

cover: fraction of skin hidden by body hair (0 bare .. 1 dense coat)
"""

LOOKS = {}

LOOKS["sapiens"] = dict(
    forehead_lines=0.35,
    face_wrinkles=0.45,
    groom=dict(
        scalp=dict(tile="fuzz", length=0.8, width=0.5, density=1.8, lift=50, droop=0.0, twist=40, segments=1, normal_bend=0.9),
        beard=dict(tile="fuzz", length=0.5, width=0.4, density=2.0, lift=50, droop=0.0, twist=40, segments=1, normal_bend=0.9),
        brows=dict(tile="brow", length=0.8, width=0.45, density=6.0, lift=8, droop=0.0, twist=10, hug=0.3, segments=2),
        lashes=dict(length_scale=1.0)),
    curl="coily", hair_rough=0.88, hair_relief=0.75,
    skin=(104, 70, 50), palm=(176, 132, 110), lips=(82, 48, 44), flush=(120, 56, 46), flush_amt=0.10,
    hair=((14, 12, 11), (44, 36, 30)), fur=((24, 19, 16), (60, 48, 40)),
    cover=dict(body=0.02, ventral=0.05, hands=0.01, head=0.0, face=0.0),
    scalp=1.0, beard=0.55, brows=1.0,
    sclera=(236, 230, 220), iris=((96, 60, 30), (44, 28, 16)),
    basis="Dark skin: genomes of early modern humans, including a ~7,000-year-old European "
          "hunter-gatherer (La Brana), carry the ancestral alleles for dark pigmentation. "
          "Hair form and beard are inferred.",
)

LOOKS["neander"] = dict(
    forehead_lines=0.3,
    face_wrinkles=0.6,
    groom=dict(
        scalp=dict(tile=("wavy", "wavy", "straight"), length=6.0, width=0.9, density=2.6, lift=8, droop=0.5, hug=0.6,
                   twist=20, segments=4, normal_bend=0.85),
        beard=dict(tile=("wavy", "fuzz"), length=2.8, width=0.8, density=3.2, lift=12, droop=0.4, twist=25, segments=3),
        brows=dict(tile="brow", length=1.0, width=0.5, density=7.0, lift=8, droop=0.0, twist=10, hug=0.3, segments=2),
        lashes=dict(length_scale=1.0)),
    hair_rough=0.88, hair_relief=0.35,
    skin=(132, 92, 66), palm=(184, 140, 116), lips=(116, 72, 62), flush=(150, 78, 62), flush_amt=0.2, mottle=1.3,
    hair=((44, 30, 22), (104, 72, 48)), fur=((58, 40, 28), (120, 88, 62)),
    cover=dict(body=0.12, ventral=0.2, hands=0.08, head=0.0, face=0.0),
    scalp=1.0, beard=0.56, brows=1.0, hairline=dict(front=(0.6, 7.0)),
    sclera=(232, 226, 214), iris=((104, 74, 40), (52, 36, 20)),
    basis="Colouring is shown mid-range on purpose. One gene variant found in two Neanderthals "
          "would have reduced pigment (paler skin, possibly reddish hair), but Neanderthal DNA "
          "inherited by living people pushes skin and hair both lighter and darker, so "
          "Neanderthals were probably as varied as we are.",
)

LOOKS["erectus"] = dict(
    forehead_lines=0.12,
    face_wrinkles=0.55,
    groom=dict(
        scalp=dict(tile="fuzz", length=0.7, width=0.5, density=1.6, lift=50, droop=0.0, twist=40, segments=1, normal_bend=0.9),
        beard=dict(tile="fuzz", length=0.45, width=0.4, density=1.6, lift=50, droop=0.0, twist=40, segments=1, normal_bend=0.9),
        brows=dict(tile="brow", length=0.8, width=0.45, density=5.0, lift=8, droop=0.0, twist=10, hug=0.3, segments=2),
        lashes=dict(length_scale=1.0)),
    curl="coily", hair_rough=0.88, hair_relief=0.75,
    skin=(92, 62, 46), palm=(160, 118, 98), lips=(72, 44, 40), flush=(108, 50, 42), flush_amt=0.08,
    hair=((14, 12, 11), (40, 33, 28)), fur=((22, 18, 15), (58, 46, 38)),
    cover=dict(body=0.14, ventral=0.18, hands=0.06, head=0.0, face=0.0),
    scalp=1.0, beard=0.4, brows=1.0, hairline=dict(front=(-0.6, 6.9)),
    sclera=(226, 216, 200), iris=((84, 52, 26), (38, 24, 14)),
    basis="Largely hairless, dark skin: the long-legged, heat-shedding build implies sweating "
          "over bare skin, and MC1R evidence suggests dark pigmentation by ~1.2 Ma.",
)

LOOKS["habilis"] = dict(
    groom=dict(
        scalp=dict(tile="fuzz", length=0.8, width=0.5, density=1.6, lift=50, droop=0.0, twist=40, segments=1, normal_bend=0.9),
        fur=dict(tile=("fuzz", "fur"), length=1.6, width=0.6, density=1.4, lift=14, droop=0.15, twist=25,
                 segments=2, normal_bend=0.85, min_cover=0.2, length_by_cover=True),
        brows=dict(tile="brow", length=0.7, width=0.45, density=4.0, lift=8, droop=0.0, twist=10, hug=0.3, segments=2),
        lashes=dict(length_scale=0.95)),
    curl="coily", hair_rough=0.88, hair_relief=0.5, under_shade=0.6, under_rough=0.9,
    face_wrinkles=0.75, forehead_lines=0.0,
    skin=(82, 58, 46), palm=(150, 112, 96), lips=(64, 42, 38), flush=(98, 48, 42), flush_amt=0.07,
    hair=((16, 13, 12), (46, 38, 32)), fur=((20, 16, 14), (62, 50, 42)),
    cover=dict(body=0.5, ventral=0.36, hands=0.25, head=0.9, face=0.02),
    scalp=1.0, beard=0.25, brows=0.6, hairline=dict(front=(0.9, 5.6), temple=0.8), nails=(110, 88, 76),
    sclera=(190, 170, 146), iris=((78, 48, 24), (34, 22, 12)),
    basis="Body hair is drawn intermediate between ape and human. When hominins lost their coat "
          "is not known from fossils; this is a mid-way assumption.",
)

LOOKS["austra"] = dict(
    groom=dict(
        scalp=dict(tile=("fur", "fur", "fuzz"), length=3.0, width=0.85, density=2.4, lift=12, droop=0.3, hug=0.5,
                   twist=25, segments=2, normal_bend=0.85),
        fur=dict(tile=("fur", "fuzz", "fur"), length=3.2, width=0.8, density=1.5, lift=12, droop=0.3, twist=25,
                 segments=2, normal_bend=0.85, min_cover=0.15, length_by_cover=True),
        lashes=dict(length_scale=0.9)),
    hair_rough=0.88, hair_relief=0.3, under_shade=0.7, under_rough=0.9,
    face_wrinkles=0.85, forehead_lines=0.0,
    skin=(70, 52, 44), palm=(142, 108, 96), lips=(70, 48, 46), flush=(86, 46, 42), flush_amt=0.06,
    hair=((15, 12, 11), (52, 42, 35)), fur=((18, 15, 13), (64, 52, 43)),
    cover=dict(body=0.88, ventral=0.6, hands=0.5, head=0.95, face=0.03),
    scalp=1.0, beard=0.15, brows=0.2, hairline=dict(front=(1.4, 4.4), temple=0.4), nails=(70, 56, 50),
    sclera=(150, 122, 96), iris=((74, 46, 24), (32, 20, 12)),
    basis="Ape-like body hair over dark skin is the conventional reconstruction; "
          "no direct evidence of hair cover or skin colour survives.",
)

LOOKS["rama"] = dict(
    face_wrinkles=1.0, forehead_lines=0.0, periorbital=0.05,
    groom=dict(
        fur=dict(tile=("shaggy", "fur", "shaggy"), length=5.0, width=1.1, density=0.95, lift=10, droop=0.6, hug=0.25,
                 twist=25, segments=2, normal_bend=0.85, min_cover=0.15, length_by_cover=True),
        lashes=dict(length_scale=0.85)),
    hair_rough=0.88, hair_relief=0.3, under_shade=0.75, under_rough=0.9,
    skin=(66, 50, 44), palm=(120, 92, 82), lips=(62, 44, 42), flush=(80, 44, 40), flush_amt=0.05,
    hair=((40, 22, 13), (98, 56, 30)), fur=((44, 24, 14), (108, 62, 34)),
    cover=dict(body=0.97, ventral=0.8, hands=0.6, head=0.98, face=0.03),
    scalp=1.0, beard=0.0, brows=0.0, hairline=dict(front=(1.6, 3.9), temple=0.3), strand=1.25, nails=(52, 40, 36),
    sclera=(96, 70, 52), iris=((70, 42, 22), (30, 18, 10)),
    basis="Rufous coat chosen only because the face of Sivapithecus resembles the orangutan's; "
          "coat colour is unknown.",
)

LOOKS["dryo"] = dict(
    face_wrinkles=1.0, forehead_lines=0.0, periorbital=0.05,
    groom=dict(
        fur=dict(tile=("fur", "fur", "shaggy"), length=3.8, width=1.0, density=1.05, lift=12, droop=0.45, hug=0.25,
                 twist=25, segments=2, normal_bend=0.85, min_cover=0.15, length_by_cover=True),
        lashes=dict(length_scale=0.85)),
    hair_rough=0.88, hair_relief=0.3, under_shade=0.75, under_rough=0.9,
    skin=(62, 48, 42), palm=(116, 90, 80), lips=(58, 42, 40), flush=(76, 42, 38), flush_amt=0.05,
    hair=((13, 11, 10), (48, 40, 34)), fur=((15, 13, 12), (56, 46, 39)),
    cover=dict(body=0.97, ventral=0.75, hands=0.6, head=0.98, face=0.03),
    scalp=1.0, beard=0.0, brows=0.0, hairline=dict(front=(1.6, 3.9), temple=0.3), strand=1.15, nails=(46, 38, 35),
    sclera=(88, 66, 50), iris=((70, 44, 24), (30, 19, 11)),
    basis="Dark coat and dark sclera follow living African apes; neither is preserved in fossils.",
)
