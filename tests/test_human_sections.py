"""Shape and deformation acceptance checks for the untextured section-built human."""
import copy,json,struct,unittest
from pathlib import Path
import numpy as np
from engine.character.spec import validate_spec,transforms
from engine.character.geometry import Field,build_mesh,audit_mesh,skin
from engine.character.checks import audit_animation
from engine.character.gltf import pack_glb

ROOT=Path(__file__).resolve().parents[1]

class HumanSectionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.spec=json.loads((ROOT/'examples/human.json').read_text());cls.mesh=build_mesh(cls.spec)
 def test_valid_connected_section_surface(self):
  self.assertEqual(validate_spec(self.spec),[]);self.assertEqual(audit_mesh(self.mesh,self.spec),[])
  self.assertTrue(all(p['type']=='sections' and len(p['rings'])>=4 for p in self.spec['primitives']))
 def test_volume_and_proportions_in_front_and_side(self):
  field=self.mesh['field'];v=self.mesh['vertices'];height=np.ptp(v[:,1]);self.assertTrue(1.76<height<1.84)
  # Measure the torso field on both axes; the whole-body union also contains the arms.
  def boundary(axis):
   low,high=0.,.235
   for _ in range(25):
    m=(low+high)/2;p=np.array([[0,1.28,0]],float);p[0,axis]=m
    if field.distances(p)[0,0]<0:low=m
    else:high=m
   return (low+high)
  width,depth=boundary(0),boundary(2)
  self.assertTrue(.38<width<.44,(width,depth));self.assertTrue(.23<depth<.28,(width,depth));self.assertLess(width/depth,1.9)
  head=next(p for p in self.spec['primitives'] if p['id']=='head');head_height=(head['rings'][-1][0]-head['rings'][0][0])*.155
  self.assertTrue(7.2<height/head_height<8.2)
 def test_ordered_sections_and_support_references_are_validated(self):
  for change in [lambda s:s['primitives'][0]['rings'].reverse(),lambda s:s['primitives'][0]['rings'][2].__setitem__(1,0),lambda s:s['joint_supports'][0].update(bone='missing')]:
   s=copy.deepcopy(self.spec);change(s);self.assertTrue(validate_spec(s))
 def test_radius_profile_uses_intermediate_sections(self):
  s=copy.deepcopy(self.spec);p=s['primitives'][0];p['rings'][4][1]=.19
  a=Field(self.spec);b=Field(s);point=np.array([[.17,.98+.4*.43,0]])
  self.assertGreater(a(point)[0],0);self.assertLess(b(point)[0],0)
 def test_actual_elbow_and_knee_angles_and_joint_extent(self):
  idx=self.mesh['field'].index;rest=self.mesh['vertices']
  for joint,up,down,frame,expected in [('elbow.L','shoulder.L','wrist.L',16,105),('elbow.R','shoulder.R','wrist.R',16,105),('knee.L','hip.L','ankle.L',38,95),('knee.R','hip.R','ankle.R',50,95)]:
   P,_=transforms(self.spec,frame);u=P[idx[joint]]-P[idx[up]];v=P[idx[down]]-P[idx[joint]];angle=np.degrees(np.arccos(np.clip(u@v/np.linalg.norm(u)/np.linalg.norm(v),-1,1)))
   self.assertAlmostEqual(angle,expected,delta=1)
   support=next(s for s in self.spec['joint_supports'] if s['bone']==joint+'.support');selection=np.linalg.norm(rest-self.mesh['field'].P[idx[joint]],axis=1)<support['radius']*.75
   deformed=skin(self.mesh,self.spec,frame)[selection];neutral=rest[selection]
   # Local covariance extent detects a pinched/flattened joint; it is not physical volume.
   ratio=np.sqrt(np.linalg.det(np.cov(deformed.T))/np.linalg.det(np.cov(neutral.T)))
   self.assertGreater(ratio,.60,(joint,ratio));self.assertLess(ratio,1.35,(joint,ratio))
 def test_full_motion_including_half_frames_has_no_intersections(self):
  errors,_,coverage=audit_animation(self.mesh,self.spec);self.assertEqual(errors,[]);self.assertEqual(coverage['checked_poses'],119);self.assertEqual(coverage['expected_poses'],119)
 def test_clay_glb_has_no_baked_images_and_finite_normals(self):
  glb,flat=pack_glb(self.mesh,self.spec,None);n=struct.unpack('<I',glb[12:16])[0];doc=json.loads(glb[20:20+n])
  self.assertNotIn('images',doc);self.assertNotIn('textures',doc);self.assertNotIn('TEXCOORD_0',doc['meshes'][0]['primitives'][0]['attributes']);self.assertTrue(np.isfinite(flat['normals']).all());np.testing.assert_allclose(np.linalg.norm(flat['normals'],axis=1),1,atol=1e-5)
