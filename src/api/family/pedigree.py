import logging
from enum import Enum

log = logging.getLogger(__name__)


class Sex(Enum):
    MALE = "male"
    FEMALE = "female"
    UNKNOWN = "unknown"


class AffectedStatus(Enum):
    AFFECTED = "affected"
    UNAFFECTED = "unaffected"
    UNKNOWN = "unknown"


class FamilyMember:
    def __init__(self, sample_id, sex=Sex.UNKNOWN, affected=AffectedStatus.UNKNOWN,
                 father_id=None, mother_id=None):
        self.sample_id = sample_id
        self.sex = sex
        self.affected = affected
        self.father_id = father_id
        self.mother_id = mother_id


class Pedigree:
    def __init__(self, family_id, members):
        self.family_id = family_id
        self.members = {m.sample_id: m for m in members}
        self.proband = None
        for m in members:
            if m.affected == AffectedStatus.AFFECTED:
                self.proband = m
                break

    def get_parents(self, sample_id):
        member = self.members.get(sample_id)
        if not member:
            return None, None
        father = self.members.get(member.father_id)
        mother = self.members.get(member.mother_id)
        return father, mother

    def is_trio(self):
        if not self.proband:
            return False
        father, mother = self.get_parents(self.proband.sample_id)
        return father is not None and mother is not None


def parse_ped_file(ped_content):
    """Parse a PED file into a Pedigree object."""
    members = []
    family_id = None
    for line in ped_content.strip().split("\n"):
        if line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) < 6:
            fields = line.split()
        if len(fields) < 6:
            continue

        fam_id, sample_id, father_id, mother_id, sex_code, affected_code = fields[:6]
        family_id = family_id or fam_id

        sex = Sex.MALE if sex_code == "1" else (Sex.FEMALE if sex_code == "2" else Sex.UNKNOWN)
        affected = AffectedStatus.AFFECTED if affected_code == "2" else (AffectedStatus.UNAFFECTED if affected_code == "1" else AffectedStatus.UNKNOWN)
        father = father_id if father_id != "0" else None
        mother = mother_id if mother_id != "0" else None

        members.append(FamilyMember(sample_id, sex, affected, father, mother))

    return Pedigree(family_id, members)
