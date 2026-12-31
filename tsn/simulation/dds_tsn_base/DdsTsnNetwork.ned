//
// SPDX-License-Identifier: LGPL-3.0-or-later
//
//

package simulation.dds_tsn_base;

import inet.networks.base.TsnNetworkBase;
import inet.node.ethernet.Eth100M;
import inet.node.tsn.TsnDevice;
import inet.node.tsn.TsnSwitch;

network DdsTsnNetwork extends TsnNetworkBase
{
    parameters:
        string brokenComponent @enum("none","link") = default("none");
        @display("bgb=3603,1957");
    submodules:
        ecu_pub: TsnDevice {
            @display("p=936,665;i=device/pc2");
        }
        // ecu_bg: TsnDevice {
        //     @display("p=936,350;i=device/pc");
        // }
        edge_sw1: TsnSwitch {
            @display("p=1383,698;i=abstract/switch");
        }
        core_sw1: TsnSwitch {
            @display("p=1900,398;i=abstract/switch");
        }
        core_sw2: TsnSwitch {
            @display("p=1859,1034;i=abstract/switch");
        }
        edge_sw2: TsnSwitch {
            @display("p=2335,755;i=abstract/switch");
        }
        ecu_sub: TsnDevice {
            @display("p=2963,751;i=device/pc2");
        }
    connections:
        ecu_pub.ethg++ <--> Eth100M <--> edge_sw1.ethg++;
        // ecu_bg.ethg++ <--> Eth100M <--> edge_sw1.ethg++;
        edge_sw1.ethg++ <--> Eth100M <--> core_sw1.ethg++;
        edge_sw1.ethg++ <--> Eth100M { @display("ls=gray,2,da"); } <--> core_sw2.ethg++ if brokenComponent != "link";
        core_sw1.ethg++ <--> Eth100M <--> edge_sw2.ethg++;
        core_sw2.ethg++ <--> Eth100M <--> edge_sw2.ethg++;
        edge_sw2.ethg++ <--> Eth100M <--> ecu_sub.ethg++;
}
