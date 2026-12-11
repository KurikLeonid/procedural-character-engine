import math,unittest
from engine.safety import segment_distance,check_pose,check_animation,validate_layer_vertices
from engine.core import SKELETON


def edge(id,a,b,r=.04):return dict(id=id,start=a,end=b,radius=r,safe_radius=r,clearance=.004)
class SafetyTests(unittest.TestCase):
 def test_distance_crossing_parallel_and_degenerate(self):
  self.assertEqual(segment_distance([-1,1,0],[1,1,0],[0,0,0],[0,2,0]),0)
  self.assertAlmostEqual(segment_distance([0,0,0],[1,0,0],[0,1,0],[1,1,0]),1)
  self.assertAlmostEqual(segment_distance([0,0,0],[0,0,0],[1,0,0],[2,0,0]),1)
  self.assertAlmostEqual(segment_distance([0,0,0],[0,0,0],[1,1,0],[1,1,0]),math.sqrt(2))
 def test_thick_segments_collide_without_crossing_centerlines(self):
  edges=[edge('edge.a','a','b'),edge('edge.b','c','d')]
  p=dict(a=[-1,1,0],b=[1,1,0],c=[0,.5,.06],d=[0,1.5,.06])
  v=check_pose(p,edges,set());self.assertEqual(v[0]['code'],'capsule_overlap')
 def test_projection_overlap_is_allowed_when_separated_in_3d(self):
  edges=[edge('edge.a','a','b'),edge('edge.b','c','d')]
  p=dict(a=[-1,1,0],b=[1,1,0],c=[0,.5,1],d=[0,1.5,1])
  self.assertEqual(check_pose(p,edges,set()),[])
 def test_only_declared_joint_unions_exempted(self):
  edges=[edge('edge.a','a','b'),edge('edge.b','b','c')];p=dict(a=[0,1,0],b=[1,1,0],c=[1,2,0])
  self.assertTrue(check_pose(p,edges,set()));self.assertEqual(check_pose(p,edges,{('edge.a','edge.b')}),[])
 def test_thickness_not_only_joint_height_above_floor(self):
  v=check_pose(dict(a=[0,.02,0],b=[1,.02,0]),[edge('edge.a','a','b')],set())
  self.assertEqual(v[0]['elements'],['edge.a','plane.floor'])
 def test_subframe_collision(self):
  skeleton=dict(edges=[edge('edge.a','a','b'),edge('edge.b','c','d')],safety=dict(allowed_joint_overlaps=[],substeps=4))
  def pose_fn(data,f):return dict(a=[-1,1,0],b=[1,1,0],c=[0,.5,1-2*f],d=[0,1.5,1-2*f])
  result=check_animation({},skeleton,pose_fn)
  self.assertIn(.5,[v['frame'] for v in result['violations']]);self.assertNotIn(0,[v['frame'] for v in result['violations']]);self.assertNotIn(1,[v['frame'] for v in result['violations']])
 def test_ids_bindings_and_future_layer_budget(self):
  edges=SKELETON['edges'];zones=SKELETON['safety_zones'];self.assertEqual(len({e['id'] for e in edges}),len(edges));self.assertEqual(len({z['id'] for z in zones}),len(zones))
  e=edges[0];z=zones[0];p={e['start']:[0,1,0],e['end']:[1,1,0]}
  self.assertEqual(z['edge'],e['id']);self.assertEqual(validate_layer_vertices(p,e,z,'layer.skin',[[.5,1,0],[.5,2,0],[float('nan'),1,0]]),[1,2])
