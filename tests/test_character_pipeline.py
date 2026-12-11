import copy,json,struct,unittest,zlib
from pathlib import Path
import numpy as np
from engine.character.spec import validate_spec,transforms
from engine.character.geometry import build_mesh,audit_mesh,skin
from engine.character.textures import bake
from engine.character.gltf import pack_glb
from engine.character.checks import triangle_hits,audit_animation
from engine.character.compiler import compile_character


def capsule_spec():
 return dict(version='character.v1',id='probe',name='Probe',description='Two arbitrary joints and one volume.',bones=[dict(id='anchor',parent=None,offset=[0,0,0],limits=[[-180,180]]*3),dict(id='distal',parent='anchor',offset=[0,.4,0],limits=[[-90,90]]*3)],primitives=[dict(id='volume',type='capsule',edge='edge.distal',layer='layer.primitives',radius=.12,color=[.3,.5,.7])],animation=dict(name='Hold',fps=2,duration=1.5,frame_count=3,tracks=[dict(bone='anchor',channel='translation',interpolation='linear',keys=[dict(frame=0,value=[0,.2,0]),dict(frame=2,value=[0,.2,0])])],actions=[]),settings=dict(voxel=.07,blend=.035,texture_size=256,max_triangles=5000,validation_substeps=1,roughness=.85),paint=[])


class CharacterPipelineTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.spec=capsule_spec();cls.mesh=build_mesh(cls.spec);cls.textures=bake(cls.mesh,cls.spec);cls.glb,cls.flat=pack_glb(cls.mesh,cls.spec,cls.textures)
 def test_no_species_or_bone_name_dependency(self):
  d=copy.deepcopy(self.spec);d['bones'][0]['id']='base';d['bones'][1].update(id='appendage',parent='base');d['primitives'][0]['edge']='edge.appendage';d['animation']['tracks'][0]['bone']='base'
  self.assertEqual(validate_spec(d),[]);other=build_mesh(d);np.testing.assert_array_equal(other['vertices'],self.mesh['vertices']);np.testing.assert_array_equal(other['faces'],self.mesh['faces'])
 def test_surface_is_closed_connected_and_within_budget(self):
  self.assertEqual(audit_mesh(self.mesh,self.spec),[]);self.assertGreater(len(self.mesh['faces']),20)
 def test_reproducibility(self):
  other=build_mesh(self.spec);np.testing.assert_array_equal(other['vertices'],self.mesh['vertices']);np.testing.assert_array_equal(other['weights'],self.mesh['weights']);self.assertEqual(bake(other,self.spec)['basecolor'],self.textures['basecolor'])
 def test_four_normalized_influences_and_bind_pose(self):
  weights=self.mesh['weights'];self.assertEqual(weights.shape[1],4);np.testing.assert_allclose(weights.sum(1),1,atol=1e-6);self.assertTrue((weights>=0).all());self.assertTrue((self.mesh['joints'][weights==0]==0).all())
  rest=copy.deepcopy(self.spec);rest['animation']['tracks']=[];np.testing.assert_allclose(skin(self.mesh,rest,0),self.mesh['vertices'],atol=1e-7)
 def test_baked_uv_and_material_maps(self):
  self.assertTrue(((self.textures['uv']>=0)&(self.textures['uv']<=1)).all())
  for name in ['basecolor','orm']:
   data=self.textures[name];self.assertEqual(data[:8],b'\x89PNG\r\n\x1a\n');self.assertEqual(struct.unpack('>II',data[16:24]),(256,256))
  self.assertNotEqual(self.textures['basecolor'],self.textures['orm'])
 def test_glb_contains_rig_weights_textures_and_animation(self):
  magic,version,length=struct.unpack('<III',self.glb[:12]);self.assertEqual((magic,version,length),(0x46546c67,2,len(self.glb)));size,kind=struct.unpack('<I4s',self.glb[12:20]);doc=json.loads(self.glb[20:20+size]);self.assertEqual(kind,b'JSON');self.assertEqual(len(doc['skins'][0]['joints']),2);attrs=doc['meshes'][0]['primitives'][0]['attributes'];self.assertTrue({'POSITION','NORMAL','TEXCOORD_0','JOINTS_0','WEIGHTS_0'}<=set(attrs));self.assertEqual(len(doc['images']),2);self.assertTrue(doc['animations'])
 def test_schema_errors_are_local_and_do_not_crash(self):
  changes=[lambda d:d['bones'][1].update(parent='distal'),lambda d:d['bones'][0].update(offset=[0,float('nan'),0]),lambda d:d['primitives'][0].update(edge=[]),lambda d:d['animation']['tracks'][0].update(bone=[]),lambda d:d['settings'].update(voxel=0),lambda d:d['animation'].update(frame_count='sixty')]
  for change in changes:
   d=copy.deepcopy(self.spec);change(d);errors=validate_spec(d);self.assertTrue(errors);self.assertTrue(all('path' in e and 'code' in e for e in errors))
 def test_triangle_checker_crossing_coplanar_and_separated(self):
  a=np.array([[[0,0,0],[1,0,0],[0,1,0]]],float);b=np.array([[[.2,.2,-1],[.2,.2,1],[.8,.2,0]]],float);self.assertTrue(triangle_hits(a,b)[0]);self.assertFalse(triangle_hits(a,b+np.array([3,0,0]))[0]);self.assertTrue(triangle_hits(a,a+np.array([.1,.1,0]))[0])
 def test_animation_audit_and_error_export_gate(self):
  errors,frames,coverage=audit_animation(self.mesh,self.spec);self.assertEqual(errors,[]);self.assertEqual(coverage['checked_poses'],3)
  d=copy.deepcopy(self.spec);d['animation']['tracks'][0]['keys'][0]['value']=[0,0,0];d['animation']['tracks'][0]['keys'][1]['value']=[0,0,0];report,files=compile_character(d);self.assertFalse(report['ok']);self.assertNotIn('character.glb',files);self.assertTrue(any(e['code']=='FLOOR_PENETRATION' for e in report['issues']))
 def test_disconnected_volumes_report_primitive_ids(self):
  d=copy.deepcopy(self.spec);d['primitives'].append(dict(id='floating',type='sphere',edge='edge.distal',layer='layer.primitives',radius=.12,center_fraction=1,offset_local=[1,0,0],color=[1,0,0]));errors=audit_mesh(build_mesh(d),d);self.assertTrue(any(e['code']=='DISCONNECTED_SURFACE' for e in errors));self.assertIn('floating',json.dumps(errors))

 def test_cli_removes_stale_export_when_validation_fails(self):
  import tempfile,contextlib,io
  from unittest.mock import patch
  from engine.character.cli import main
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);source=root/'spec.json';source.write_text('{}');(root/'character.glb').write_bytes(b'old')
   with patch('sys.argv',['character-engine',str(source),'--out',str(root)]),patch('engine.character.cli.compile_character',return_value=({'ok':False,'issues':[]},{})),contextlib.redirect_stdout(io.StringIO()):
    self.assertEqual(main(),2)
   self.assertFalse((root/'character.glb').exists())
