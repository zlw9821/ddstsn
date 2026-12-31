package simulation.dds_tsn_hybrid;

import inet.networks.base.TsnNetworkBase;
import inet.node.ethernet.Eth100M;
import inet.node.tsn.TsnDevice;
import inet.node.tsn.TsnSwitch;

// 5-hop linear topology for pipeline alignment validation
// source -> sw1 -> sw2 -> sw3 -> sw4 -> sw5 -> sink
network LinearTsnNetwork extends TsnNetworkBase
{
    submodules:
        source: TsnDevice {
            @display("p=200,400");
        }
        sw1: TsnSwitch {
            @display("p=500,400");
        }
        sw2: TsnSwitch {
            @display("p=800,400");
        }
        sw3: TsnSwitch {
            @display("p=1100,400");
        }
        sw4: TsnSwitch {
            @display("p=1400,400");
        }
        sw5: TsnSwitch {
            @display("p=1700,400");
        }
        sink: TsnDevice {
            @display("p=2000,400");
        }
    connections:
        source.ethg++ <--> Eth100M <--> sw1.ethg++;
        sw1.ethg++ <--> Eth100M <--> sw2.ethg++;
        sw2.ethg++ <--> Eth100M <--> sw3.ethg++;
        sw3.ethg++ <--> Eth100M <--> sw4.ethg++;
        sw4.ethg++ <--> Eth100M <--> sw5.ethg++;
        sw5.ethg++ <--> Eth100M <--> sink.ethg++;
}
