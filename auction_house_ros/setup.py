from glob import glob

from setuptools import setup

name = 'auction_house_ros'
setup(
    name=name,
    version='0.1.0',
    packages=[name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + name]),
        ('share/' + name, ['package.xml']),
        ('share/' + name + '/launch', glob('launch/*.launch.xml')),
    ],
    install_requires=['setuptools'],
    entry_points={'console_scripts': [
        'auction_node = auction_house_ros.auction_node:main',
        'request = auction_house_ros.request:main',
        'swarm_view = auction_house_ros.view:main',
        'clear_furniture = auction_house_ros.clear_furniture:main',
    ]},
)
